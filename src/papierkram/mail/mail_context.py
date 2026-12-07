"""What the mail commands share: settings, profile, index, rules - built from the AppContext."""
from __future__ import annotations

from typing import TYPE_CHECKING

from .finance_filter import FinanceFilter
from .finance_rule_set import FinanceRuleSet
from .mail_index import MailIndex
from .mail_settings import MailSettings
from .thunderbird_profile import ThunderbirdProfile

if TYPE_CHECKING:
    from ..app_context import AppContext


class MailContext:
    def __init__(self, ctx: "AppContext"):
        self.ctx = ctx
        self.settings = MailSettings.from_section(ctx.config.section("mail"))

    def profile(self) -> ThunderbirdProfile:
        return ThunderbirdProfile.locate(self.settings.thunderbird_profile)

    def finance_rules(self) -> FinanceRuleSet:
        """the finance rule file ([mail] finance_rules, else the one shipped with the module)"""
        return FinanceRuleSet.load(self.settings.finance_rules)

    def finance_filter(self) -> FinanceFilter:
        return FinanceFilter(self.finance_rules())

    def open_index(self, create: bool = False) -> MailIndex:
        """the mail index; create=False raises if 'papierkram mail index' never ran"""
        return MailIndex(self.ctx.data_dir.mail_index_path, create=create)
