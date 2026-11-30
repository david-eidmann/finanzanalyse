"""Second pass of the counterparty resolution: unites the ordinary payees (no own account, security,
bank or intermediary) over the facts their bookings share.

Facts are nodes 'cid:<id>', 'iban:<IBAN>', 'name:<normalised name>'; a booking links its facts.
  - names with the same letters (blanks ignored) are one node group; a name damaged by the export
    (U+FFFD) is read as the one intact name it can stand for, if there is exactly one
  - a creditor id or IBAN links all names seen with it, unless those names fall into two or more
    clusters of unrelated names (NameSimilarity): then it is a shared account (aggregator account of a
    card acquirer, a collecting creditor id) and links only related names among each other
The canonical key of a group is its strongest fact (creditor id > IBAN > name, the most frequent one,
ties alphabetically); all other facts become aliases. Unions are order independent, so the same set
of bookings always yields the same keys."""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable

from .booking_facts import BookingFacts
from .counterparty import Counterparty
from .display_name_chooser import DisplayNameChooser
from .name_normalizer import NameNormalizer
from .name_similarity import NameSimilarity
from .union_find import UnionFind

_RANK = {"cid": 0, "iban": 1, "name": 2}
_BASIS = {"cid": "creditor_id", "iban": "iban", "name": "name"}
_LABEL = {"cid": "Gläubiger-ID", "iban": "IBAN", "name": "Name"}


class PayeeGrouping:
    def __init__(self, facts: Iterable[BookingFacts], normalizer: NameNormalizer, similarity: NameSimilarity,
                 chooser: DisplayNameChooser):
        self.normalizer = normalizer
        self.similarity = similarity
        self.chooser = chooser
        self.facts = [f for f in facts if not f.fixed]
        self._intact_names = sorted({f.name for f in self.facts if f.name and not self._damaged(f)})
        self._repair = {f.spelling: self._repaired(f) for f in self.facts if self._damaged(f)}
        self.shared: dict[str, list[list[str]]] = {}       # account node -> clusters of unrelated names
        self._uf = UnionFind()
        self._node_bookings: Counter = Counter()
        self._compact: dict[str, str] = {}                 # name without blanks -> smallest name node
        self._build()
        self._groups: dict[object, Counterparty] = {}
        self._group_size: dict[str, tuple[int, int]] = {}  # key -> (bookings, spellings)
        self._finish()

    # --- public ----------------------------------------------------------------------------------

    def counterparties(self) -> list[Counterparty]:
        return sorted({cp.key: cp for cp in self._groups.values()}.values(), key=lambda cp: cp.key)

    def resolve(self, f: BookingFacts) -> Counterparty:
        """the group of these facts; facts never seen form a counterparty of their own"""
        for node in self._nodes(f):
            if node in self._uf and self._uf.find(node) in self._groups:
                return self._groups[self._uf.find(node)]
        key = self._own_key(f)
        return Counterparty(key=key, name=self.chooser.choose(Counter([f.spelling])) or key.split(":", 1)[1],
                            basis=_BASIS[key.split(":", 1)[0]])

    def explain(self, f: BookingFacts) -> list[str]:
        lines = []
        name = self.name_of(f)
        if f.spelling:
            lines.append(f"Name '{f.spelling}' normalisiert zu '{f.name}'.")
            if name != f.name:
                lines.append(f"Beschädigte Schreibung (Exportfehler) als '{name}' gelesen, den einzigen passenden Namen.")
        for kind, value in (("cid", f.creditor_id), ("iban", f.iban)):
            if not value:
                continue
            node = f"{kind}:{value}"
            if node in self.shared:
                lines.append(f"{_LABEL[kind]} {value} nutzen {len(self.shared[node])} verschiedene Empfänger "
                             f"(Sammelkonto): verbindet nur ähnliche Namen.")
            else:
                lines.append(f"{_LABEL[kind]} {value} gehört zu einem Empfänger und verbindet seine Buchungen.")
        cp = self.resolve(f)
        bookings, spellings = self._group_size.get(cp.key, (1, 1))
        lines.append(f"Gegenpartei aus {bookings} Buchung(en) mit {spellings} Schreibweise(n); Schlüssel aus dem "
                     f"stärksten Merkmal ({_LABEL[cp.key.split(':', 1)[0]]}): {cp.key}.")
        if cp.aliases:
            shown = sorted(cp.aliases)
            more = f" und {len(shown) - 6} weitere" if len(shown) > 6 else ""
            lines.append(f"Ebenfalls zugeordnet über: {', '.join(shown[:6])}{more}.")
        return lines

    def name_of(self, f: BookingFacts) -> str:
        """the normalised name, a damaged spelling replaced by its intact counterpart"""
        if self._damaged(f):
            return self._repair.get(f.spelling) or self._repaired(f)
        return f.name

    # --- building --------------------------------------------------------------------------------

    def _build(self) -> None:
        names_by_account: dict[str, set[str]] = defaultdict(set)
        for f in self.facts:
            name = self.name_of(f)
            if name:
                self._add_name(name)
                for node in self._account_nodes(f):
                    names_by_account[node].add(name)
            else:                                           # no name: the account facts are all there is
                nodes = self._account_nodes(f)
                for node in nodes:
                    self._uf.add(node)
                    self._uf.union(nodes[0], node)
        for node in sorted(names_by_account):
            clusters = self._clusters(sorted(names_by_account[node]))
            if len(clusters) == 1:
                self._uf.add(node)
                for name in clusters[0]:
                    self._uf.union(node, f"name:{name}")
            else:
                self.shared[node] = clusters
                for cluster in clusters:
                    for name in cluster:
                        self._uf.union(f"name:{cluster[0]}", f"name:{name}")
        for f in self.facts:
            name = self.name_of(f)
            for node in self._account_nodes(f) + ([f"name:{name}"] if name else []):
                if node in self._uf:
                    self._node_bookings[node] += 1

    def _add_name(self, name: str) -> None:
        node = f"name:{name}"
        self._uf.add(node)
        compact = name.replace(" ", "")
        if compact in self._compact:
            self._uf.union(self._compact[compact], node)
            self._compact[compact] = min(self._compact[compact], node)
        else:
            self._compact[compact] = node

    def _clusters(self, names: list[str]) -> list[list[str]]:
        uf = UnionFind(names)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                if self.similarity.related(a, b):
                    uf.union(a, b)
        return uf.components()

    def _finish(self) -> None:
        members: dict[object, list[BookingFacts]] = defaultdict(list)
        for f in self.facts:
            members[self._uf.find(self._anchor(f))].append(f)
        nodes_by_root: dict[object, list[str]] = defaultdict(list)
        for root, nodes in ((self._uf.find(c[0]), c) for c in self._uf.components()):
            nodes_by_root[root] = nodes
        for root, facts in members.items():
            nodes = [n for n in nodes_by_root[root] if self._node_bookings[n]]
            key = min(nodes, key=lambda n: (_RANK[n.split(":", 1)[0]], -self._node_bookings[n], n))
            spellings = Counter(f.spelling for f in facts if f.spelling)
            name = self.chooser.choose(spellings) or key.split(":", 1)[1]
            self._groups[root] = Counterparty(key=key, name=name, basis=_BASIS[key.split(":", 1)[0]],
                                              aliases=frozenset(nodes) - {key})
            self._group_size[key] = (len(facts), len(spellings))

    # --- facts of one booking --------------------------------------------------------------------

    def _nodes(self, f: BookingFacts) -> list[str]:
        """the fact nodes of a booking, strongest first; the name also via its blank-free form"""
        nodes = self._account_nodes(f)
        name = self.name_of(f)
        if name:
            nodes.append(f"name:{name}")
            compact = self._compact.get(name.replace(" ", ""))
            if compact:
                nodes.append(compact)
        return nodes

    @staticmethod
    def _account_nodes(f: BookingFacts) -> list[str]:
        return [n for n in (f.creditor_id and f"cid:{f.creditor_id}", f.iban and f"iban:{f.iban}") if n]

    def _anchor(self, f: BookingFacts) -> str:
        name = self.name_of(f)
        return f"name:{name}" if name else self._account_nodes(f)[0]

    def _own_key(self, f: BookingFacts) -> str:
        for node in self._account_nodes(f):
            if node not in self.shared:
                return node
        name = self.name_of(f)
        if name:
            return f"name:{name}"
        return self._account_nodes(f)[0]

    def _damaged(self, f: BookingFacts) -> bool:
        return "�" in (f.spelling or "")

    def _repaired(self, f: BookingFacts) -> str:
        pattern = self.normalizer.damage_pattern(f.spelling)
        matches = {n.replace(" ", ""): n for n in self._intact_names if pattern.match(n)}
        return next(iter(matches.values())) if len(matches) == 1 else f.name
