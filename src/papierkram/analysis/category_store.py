"""The only SQL of the analysis on category, category_rule and transaction_category.

category and category_rule are an index of regeln/ (sync keeps ids stable: categories by path, rules by
name); transaction_category rows with assigned_by='rule' are derived and replaced by every run, rows
with assigned_by='manual' are Gunnar's truth and are only changed by set_manual/clear_manual.
Every method writes only what differs, so an unchanged re-run performs no write at all."""
from __future__ import annotations

import dataclasses
from collections.abc import Mapping

from ..db.database import Database
from .analysis_error import AnalysisError
from .assignment import Assignment
from .category import Category
from .rule import Rule
from .rule_set import RuleSet


class CategoryStore:
    _CATEGORY_COLUMNS = ("name", "parent_id", "kind", "role", "fixed", "insurance_kind", "path")
    _RULE_COLUMNS = ("category_id", "priority", "active", "account_id", "direction", "counterparty_pattern",
                     "purpose_pattern", "booking_text_pattern", "counterparty_iban", "creditor_id",
                     "mandate_reference", "amount_min_cents", "amount_max_cents", "account_kind",
                     "own_account_kind", "via_pattern")

    def __init__(self, db: Database):
        self.db = db

    # --- taxonomy and rules ------------------------------------------------------------
    def sync(self, rule_set: RuleSet) -> RuleSet:
        """make category/category_rule the index of rule_set; returns it with the database ids filled"""
        with self.db.transaction():
            existing = self._category_rows()
            removed = {path: row["id"] for path, row in existing.items() if path not in rule_set.categories}
            self._refuse_removing_manual(removed)
            categories = self._upsert_categories(rule_set, existing)
            rules = self._upsert_rules(rule_set, categories)
            if removed:
                marks = ",".join("?" * len(removed))
                ids = list(removed.values())
                self.db.execute(f"DELETE FROM transaction_category WHERE assigned_by = 'rule' "
                                f"AND category_id IN ({marks})", ids)
                self.db.execute(f"DELETE FROM category_rule WHERE category_id IN ({marks})", ids)
                for path in sorted(removed, key=lambda p: -p.count("/")):  # children before parents
                    self.db.execute("DELETE FROM category WHERE id = ?", (removed[path],))
        return RuleSet(categories.values(), rules)

    def _category_rows(self) -> dict[str, dict]:
        rows = {r["id"]: dict(r) for r in self.db.query(
            f"SELECT id, {', '.join(self._CATEGORY_COLUMNS)} FROM category")}

        def path_of(row: dict, depth: int = 0) -> str:
            if row["path"]:
                return row["path"]
            parent = rows.get(row["parent_id"])  # a row from before 0300: derive the path from its parents
            return row["name"] if parent is None or depth > 10 else f"{path_of(parent, depth + 1)}/{row['name']}"

        return {path_of(r): r for r in rows.values()}

    def _refuse_removing_manual(self, removed: Mapping[str, int]) -> None:
        for path, category_id in removed.items():
            count = self.db.query_one("SELECT count(*) FROM transaction_category WHERE assigned_by = 'manual' "
                                      "AND category_id = ?", (category_id,))[0]
            if count:
                raise AnalysisError(
                    f"Kategorie '{path}' steht nicht mehr in kategorien.toml, trägt aber {count} manuelle "
                    f"Zuordnung(en) - erst mit 'papierkram categorize --set' umhängen oder '--unset', "
                    f"oder die Kategorie wieder aufnehmen")

    def _upsert_categories(self, rule_set: RuleSet, existing: dict[str, dict]) -> dict[str, Category]:
        result: dict[str, Category] = {}
        for path, c in rule_set.categories.items():  # file order: parents first
            parent_id = result[path.rsplit("/", 1)[0]].id if "/" in path else None
            values = (c.name, parent_id, c.kind, c.role, int(c.fixed), c.insurance_kind, c.path)
            row = existing.get(path)
            if row is None:
                cur = self.db.execute(f"INSERT INTO category ({', '.join(self._CATEGORY_COLUMNS)}) "
                                      f"VALUES ({','.join('?' * len(values))})", values)
                category_id = cur.lastrowid
            else:
                category_id = row["id"]
                if tuple(row[k] for k in self._CATEGORY_COLUMNS) != values:
                    self.db.execute(f"UPDATE category SET {', '.join(k + ' = ?' for k in self._CATEGORY_COLUMNS)} "
                                    f"WHERE id = ?", (*values, category_id))
            result[path] = dataclasses.replace(c, id=category_id)
        return result

    def _upsert_rules(self, rule_set: RuleSet, categories: dict[str, Category]) -> list[Rule]:
        existing = {r["name"]: dict(r) for r in self.db.query(
            f"SELECT id, name, {', '.join(self._RULE_COLUMNS)} FROM category_rule")}
        result = []
        for rule in rule_set.rules:
            category = categories[rule.category.path]
            values = (category.id, rule.position, 1, None, rule.direction, rule.counterparty_pattern,
                      rule.purpose_pattern, rule.booking_text_pattern, rule.counterparty_iban, rule.creditor_id,
                      rule.mandate_reference, rule.amount_min_cents, rule.amount_max_cents, rule.account_kind,
                      rule.own_account_kind, rule.via_pattern)
            row = existing.pop(rule.name, None)
            if row is None:
                cur = self.db.execute(f"INSERT INTO category_rule (name, {', '.join(self._RULE_COLUMNS)}) "
                                      f"VALUES (?, {','.join('?' * len(values))})", (rule.name, *values))
                rule_id = cur.lastrowid
            else:
                rule_id = row["id"]
                if tuple(row[k] for k in self._RULE_COLUMNS) != values:
                    self.db.execute(f"UPDATE category_rule SET {', '.join(k + ' = ?' for k in self._RULE_COLUMNS)} "
                                    f"WHERE id = ?", (*values, rule_id))
            result.append(dataclasses.replace(rule, category=category, id=rule_id))
        for row in existing.values():  # rules that left the file: their bookings are re-evaluated
            self.db.execute("DELETE FROM transaction_category WHERE rule_id = ?", (row["id"],))
            self.db.execute("DELETE FROM category_rule WHERE id = ?", (row["id"],))
        return result

    # --- assignments -------------------------------------------------------------------
    def replace_rule_assignments(self, matches: Mapping[int, Rule | None]) -> int:
        """the rule assignments become exactly matches (booking id -> rule, None = no rule); bookings
        missing from matches lose theirs. Returns the number of rows written."""
        current = {r["transaction_id"]: (r["rule_id"], r["category_id"]) for r in self.db.query(
            "SELECT transaction_id, rule_id, category_id FROM transaction_category WHERE assigned_by = 'rule'")}
        inserts, updates = [], []
        for booking_id, rule in matches.items():
            if rule is None:
                continue
            if rule.id is None or rule.category.id is None:
                raise AnalysisError(f"Regel '{rule.name}' ist nicht in der Datenbank (erst CategoryStore.sync)")
            wanted = (rule.id, rule.category.id)
            have = current.get(booking_id)
            if have is None:
                inserts.append((booking_id, *wanted))
            elif have != wanted:
                updates.append((*wanted, booking_id))
        deletes = [(booking_id,) for booking_id in current if matches.get(booking_id) is None]
        with self.db.transaction():
            self.db.executemany("INSERT INTO transaction_category (transaction_id, rule_id, category_id, "
                                "assigned_by) VALUES (?, ?, ?, 'rule')", inserts)
            self.db.executemany("UPDATE transaction_category SET rule_id = ?, category_id = ?, "
                                "assigned_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') "
                                "WHERE transaction_id = ? AND assigned_by = 'rule'", updates)
            self.db.executemany("DELETE FROM transaction_category WHERE transaction_id = ? AND assigned_by = 'rule'",
                                deletes)
        return len(inserts) + len(updates) + len(deletes)

    def set_manual(self, booking_id: int, category: Category) -> bool:
        """Gunnar's own category for a booking; False when it already was exactly that"""
        if category.id is None:
            raise AnalysisError(f"Kategorie '{category.path}' ist nicht in der Datenbank (erst sync)")
        row = self.db.query_one("SELECT category_id FROM transaction_category WHERE transaction_id = ? "
                                "AND assigned_by = 'manual'", (booking_id,))
        if row is not None and row["category_id"] == category.id:
            return False
        with self.db.transaction():
            self.db.execute(
                "INSERT INTO transaction_category (transaction_id, category_id, assigned_by) VALUES (?, ?, 'manual') "
                "ON CONFLICT (transaction_id, assigned_by) DO UPDATE SET category_id = excluded.category_id, "
                "assigned_at = excluded.assigned_at", (booking_id, category.id))
        return True

    def clear_manual(self, booking_id: int) -> bool:
        with self.db.transaction():
            cur = self.db.execute("DELETE FROM transaction_category WHERE transaction_id = ? "
                                  "AND assigned_by = 'manual'", (booking_id,))
        return cur.rowcount > 0

    def unclear_category(self) -> Category | None:
        """the synced category with role 'unklar'; None before the first categorisation"""
        r = self.db.query_one("SELECT id, name, path, kind, role, fixed, insurance_kind FROM category "
                              "WHERE role = 'unklar' ORDER BY id LIMIT 1")
        if r is None:
            return None
        return Category(path=r["path"] or r["name"], kind=r["kind"], role=r["role"], fixed=bool(r["fixed"]),
                        insurance_kind=r["insurance_kind"], id=r["id"])

    def assignments(self) -> dict[int, Assignment]:
        """booking id -> Assignment for every booking that has a row (manual wins over rule)"""
        rows = self.db.query(
            "SELECT tc.transaction_id, tc.assigned_by, r.name AS rule_name, c.id, c.name, c.path, c.kind, c.role, "
            "c.fixed, c.insurance_kind FROM transaction_category tc JOIN category c ON c.id = tc.category_id "
            "LEFT JOIN category_rule r ON r.id = tc.rule_id ORDER BY tc.transaction_id")
        rule: dict[int, tuple[str, Category]] = {}
        manual: dict[int, Category] = {}
        for r in rows:
            category = Category(path=r["path"] or r["name"], kind=r["kind"], role=r["role"] or "sonstiges",
                                fixed=bool(r["fixed"]), insurance_kind=r["insurance_kind"], id=r["id"])
            if r["assigned_by"] == "manual":
                manual[r["transaction_id"]] = category
            else:
                rule[r["transaction_id"]] = (r["rule_name"], category)
        result = {}
        for booking_id in sorted(rule.keys() | manual.keys()):
            rule_name, rule_category = rule.get(booking_id, (None, None))
            if booking_id in manual:
                result[booking_id] = Assignment(booking_id, manual[booking_id], "manual", rule_name, rule_category)
            else:
                result[booking_id] = Assignment(booking_id, rule_category, "rule", rule_name)
        return result
