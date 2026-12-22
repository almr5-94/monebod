"""Monebod's film company: the canon (bible), atomic shots, the shot compiler, the script supervisor,
the production office and the department roster. See ``skills/studio/README.md``."""

from lib.film_company.compiler import compile_sheet, compile_shot
from lib.film_company.continuity import check_continuity
from lib.film_company.office import plan_office
from lib.film_company.shots import resolve_shots

__all__ = ["resolve_shots", "compile_sheet", "compile_shot", "check_continuity", "plan_office"]
