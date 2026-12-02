"""Prototype de l'issue #69 (esthetique terminal retro) : la recette E18a complete rejouee sur la vraie page
/v2/parcours avec la couche docs/design-system/prototypes/terminal-retro.css appliquee par le CSSOM (aucune page
ne la charge, la CSP est inchangee). Clavier seul, ordre de tabulation, resolutions, contrastes, cibles,
budgets et session telephone en theme sombre doivent rester verts. Captures avec FORGE_E2E_SCREENSHOTS.

Actif avec FORGE_E2E=1, geckodriver et firefox. Hors CI tant que le prototype n'est pas valide.
"""
import unittest
from pathlib import Path

from tests import test_e2e_acceptance_firefox as acceptance
from tests import test_e2e_journey_firefox as journey

PROTOTYPE = (Path(__file__).resolve().parents[1] / "docs" / "design-system" / "prototypes" / "terminal-retro.css").read_text(encoding="utf-8")
APPLY = """
const sheet = new CSSStyleSheet();
sheet.replaceSync(arguments[0]);
document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
return getComputedStyle(document.querySelector('.topbar h1'), '::before').content;
"""


class PrototypeLayer:
    def load(self):
        journey.open_v2(self)
        self.assertEqual(self.js(APPLY, PROTOTYPE), '"$ "')  # couche appliquee
        self.js(acceptance.ERROR_CAPTURE)


class PrototypeAcceptanceTests(PrototypeLayer, acceptance.FirefoxAcceptanceTests):
    def capture(self, name):
        super().capture("proto69-" + name)


class PrototypePhoneDarkTests(PrototypeLayer, acceptance.FirefoxPhoneDarkTests):
    def capture(self, name):
        super().capture("proto69-" + name)


if __name__ == "__main__":
    unittest.main()
