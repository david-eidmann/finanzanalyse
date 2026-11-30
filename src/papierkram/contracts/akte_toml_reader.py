"""Reads and validates akte.toml (format: docs/akten.md) into an AkteRecord. Every violation is an
AkteTomlError with file and key; unknown keys are errors too (a typo must not silently drop data)."""
from __future__ import annotations

import datetime as dt
import hashlib
import re
import tomllib
from pathlib import Path

from .akte_record import AkteRecord
from .akte_toml_error import AkteTomlError
from .contract_status import ContractStatus
from .contract_term import ContractTerm
from .dated_note import DatedNote
from .payee import Payee
from .payment_interval import PaymentInterval
from .period import Period
from .premium import Premium
from .toml_fields import TomlFields


class AkteTomlReader:
    FILE_NAME = "akte.toml"
    TOP_KEYS = {"titel", "anbieter", "art", "vertragsnummer", "status", "notizen",
                "laufzeit", "zahlung", "zahlungsempfaenger", "beitrag", "termin"}
    TERM_KEYS = {"beginn", "erstes_ende", "dauer", "verlaengerung", "kuendigungsfrist",
                 "kuendigungsfrist_text", "ende"}
    PAYMENT_KEYS = {"intervall"}
    PAYEE_KEYS = {"name_muster", "iban", "glaeubiger_id", "mandatsreferenz"}
    PREMIUM_KEYS = {"ab", "betrag", "intervall", "festgesetzt", "quelle", "notiz"}
    NOTE_KEYS = {"datum", "art", "text", "quelle"}
    KIND_PATTERN = re.compile(r"^[a-z0-9_]+$")

    def read(self, path: Path, akte_key: str) -> AkteRecord:
        path = Path(path)
        data = path.read_bytes()
        try:
            table = tomllib.loads(data.decode("utf-8-sig"))
        except UnicodeDecodeError as e:
            raise AkteTomlError(path, "", f"keine UTF-8-Datei ({e.reason} an Byte {e.start})") from None
        except tomllib.TOMLDecodeError as e:
            raise AkteTomlError(path, "", f"kein gültiges TOML: {e}") from None
        f = TomlFields(path, table)
        f.check_keys(self.TOP_KEYS)
        payment = f.subtable("zahlung")
        payment.check_keys(self.PAYMENT_KEYS)
        interval = payment.choice("intervall", PaymentInterval.months)
        kind = f.text("art")
        if kind and not self.KIND_PATTERN.match(kind):
            raise f.error("art", f"{kind!r}: nur Kleinbuchstaben, Ziffern und _ (z. B. kfz_haftpflicht)")
        status = f.choice("status", ContractStatus.to_db) or "active"
        term = self._term(f.subtable("laufzeit"))
        if status in ("cancelled", "ended") and term.end_date is None:
            raise f.error("status", f"'{ContractStatus.german(status)}' braucht [laufzeit] ende (Vertragsende)")
        return AkteRecord(
            akte_key=akte_key,
            title=f.text("titel", required=True),
            provider=f.text("anbieter"),
            kind=kind,
            contract_number=f.text("vertragsnummer"),
            status=status,
            term=term,
            payment_interval_months=interval,
            payees=tuple(self._payee(p) for p in f.array_of_tables("zahlungsempfaenger")),
            premiums=self._premiums(f.array_of_tables("beitrag"), interval),
            notes=tuple(self._note(n) for n in f.array_of_tables("termin")),
            notes_file=f.text("notizen"),
            toml_sha256=hashlib.sha256(data).hexdigest(),
        )

    def _term(self, t: TomlFields) -> ContractTerm:
        t.check_keys(self.TERM_KEYS)
        start = t.date("beginn")
        first_end = t.date("erstes_ende")
        duration = t.period("dauer")
        if duration is not None:
            if start is None:
                raise t.error("dauer", "braucht beginn")
            computed = duration.after(start) - dt.timedelta(days=1)
            if first_end is not None and first_end != computed:
                raise t.error("erstes_ende", f"{first_end} passt nicht zu beginn {start} + dauer "
                                             f"{duration.text()} (= {computed}); eins von beiden weglassen")
            first_end = computed
        renewal_kind, renewal = self._renewal(t)
        try:
            return ContractTerm(start=start, first_term_end=first_end, renewal_kind=renewal_kind,
                                renewal=renewal, notice=t.period("kuendigungsfrist"),
                                notice_text=t.text("kuendigungsfrist_text"), end_date=t.date("ende"))
        except ValueError as e:
            raise t.error("", str(e)) from None

    @staticmethod
    def _renewal(t: TomlFields) -> tuple[str | None, Period | None]:
        text = t.text("verlaengerung")
        if text is None:
            return None, None
        if text.lower() in (ContractTerm.OPEN_ENDED, ContractTerm.FIXED):
            return text.lower(), None
        period = t.period("verlaengerung")
        if not period.is_months:
            raise t.error("verlaengerung", f"{text!r}: in Monaten oder Jahren angeben, "
                                           "oder 'unbefristet' / 'keine'")
        return ContractTerm.RENEWS, period

    @staticmethod
    def _payee(p: TomlFields) -> Payee:
        p.check_keys(AkteTomlReader.PAYEE_KEYS)
        pattern = p.text("name_muster")
        if pattern is not None:
            try:
                re.compile(pattern)
            except re.error as e:
                raise p.error("name_muster", f"kein gültiger regulärer Ausdruck: {e}") from None
        try:
            return Payee(iban=p.choice("iban", Payee.normalize_iban),
                         creditor_id=p.choice("glaeubiger_id", Payee.normalize_creditor_id),
                         mandate_reference=p.text("mandatsreferenz"), name_pattern=pattern)
        except ValueError:
            raise p.error("", "mindestens eins von name_muster, iban, glaeubiger_id, mandatsreferenz") from None

    @staticmethod
    def _premiums(tables: list[TomlFields], default_interval: int | None) -> tuple[Premium, ...]:
        result, seen = [], set()
        for b in tables:
            b.check_keys(AkteTomlReader.PREMIUM_KEYS)
            interval = b.choice("intervall", PaymentInterval.months) or default_interval
            if interval is None:
                raise b.error("intervall", "fehlt (hier oder als [zahlung] intervall angeben)")
            premium = Premium(valid_from=b.date("ab", required=True), amount_cents=b.cents("betrag"),
                              interval_months=interval, set_on=b.date("festgesetzt"),
                              source_document=b.text("quelle"), note=b.text("notiz"))
            key = (premium.valid_from, premium.set_on)
            if key in seen:
                raise b.error("ab", f"zweiter Beitrag ab {premium.valid_from} mit gleichem 'festgesetzt'; "
                                    "ein ersetzter Beitrag braucht ein anderes festgesetzt-Datum")
            seen.add(key)
            result.append(premium)
        return tuple(result)

    @staticmethod
    def _note(n: TomlFields) -> DatedNote:
        n.check_keys(AkteTomlReader.NOTE_KEYS)
        kind = n.text("art", required=True)
        if kind not in DatedNote.KINDS:
            raise n.error("art", f"{kind!r}: erlaubt sind {', '.join(DatedNote.KINDS)}")
        return DatedNote(date=n.date("datum", required=True), kind=kind, text=n.text("text", required=True),
                         source_document=n.text("quelle"))
