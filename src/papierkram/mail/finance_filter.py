"""Finance-relevance pre-filter: sender-domain and keyword rules from FinanceRuleSet, applied to
sender domain, subject, attachment names and text of one message.

Per class: domain hit (domain_weight) + subject keyword (subject) + attachment-name keyword
(attachment) + body keyword (body), each counted once per class; exclude.subject_keywords add
the penalty. The best class wins; >= min_score is relevant ('mittel'), >= high_score 'hoch'.
A sender in exclude.domains is never relevant."""
from __future__ import annotations

from .finance_rule_set import FinanceRuleSet
from .finance_verdict import FinanceVerdict
from .tokenized_text import TokenizedText


class FinanceFilter:
    def __init__(self, rules: FinanceRuleSet):
        self.rules = rules

    def classify(self, from_domain: str, subject: str, attachment_names: str, body: str) -> FinanceVerdict:
        rules = self.rules
        subject_t, names_t, body_t = TokenizedText(subject), TokenizedText(attachment_names), TokenizedText(body)
        signals = ",".join(name for name, matcher in rules.signals.items()
                           if matcher.first(subject_t) or matcher.first(body_t))
        excluded = FinanceRuleSet.domain_matches(from_domain, rules.exclude_domains)
        if excluded:
            return FinanceVerdict.irrelevant(f"Absender ausgeschlossen ({excluded})", signals)
        penalty_hit = rules.penalty_keywords.first(subject_t)
        penalty = rules.weights["penalty"] if penalty_hit else 0
        best: tuple[int, str, list[str]] | None = None
        w = rules.weights
        for rule in rules.classes:
            score, reasons = 0, []
            domain = FinanceRuleSet.domain_matches(from_domain, rule.domains)
            if domain:
                score += rule.domain_weight
                reasons.append(f"Absender {domain}")
            for weight, label, text in ((w["subject"], "Betreff", subject_t),
                                        (w["attachment"], "Anhang", names_t),
                                        (w["body"], "Text", body_t)):
                hit = rule.keywords.first(text)
                if hit:
                    score += weight
                    reasons.append(f"{label}: {hit}")
            if reasons and (best is None or score > best[0]):
                best = (score, rule.name, reasons)
        if best is None:
            return FinanceVerdict.irrelevant("", signals)
        score, name, reasons = best
        score += penalty
        if penalty_hit:
            reasons.append(f"Abzug Betreff: {penalty_hit}")
        reason = "; ".join(reasons)
        if score < rules.min_score:
            return FinanceVerdict(None, None, score, reason, signals)
        level = "hoch" if score >= rules.high_score else "mittel"
        return FinanceVerdict(name, level, score, reason, signals)
