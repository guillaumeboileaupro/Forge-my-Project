"""Audit d'accessibilite du parcours v2 dans Firefox reel (E18), en preparation de la checklist Orca :
noms accessibles calcules par le moteur d'accessibilite de Firefox (WebDriver « computed label »),
references ARIA valides et identifiants uniques, dans les etats principaux du parcours (questionnaire,
apercu, atelier, palette, skills, comparaison). Ne remplace pas le passage d'un lecteur d'ecran.

Actif avec FORGE_E2E=1, geckodriver et firefox.
"""
import unittest

from tests import test_e2e_firefox as base
from tests import test_e2e_journey_firefox as journey
from tests import test_e2e_acceptance_firefox as acceptance
from tests import test_e2e_parity_firefox as parity

ENABLED = base.ENABLED
ELEMENT = base.ELEMENT

# Elements focalisables ou actionnables visibles (le diagramme SVG a son equivalent dans l'arborescence).
INTERACTIVE = """
const out = [];
const scope = document.querySelector('dialog[open]') || document;  // dialogue modal : le reste est inerte
for (const node of scope.querySelectorAll('button, a[href], input:not([type="hidden"]), select, textarea, summary,'
    + ' [role="tab"], [role="separator"][tabindex], [role="option"], [tabindex="0"]')) {
  if (node.closest('svg, [hidden], [inert]') || node.closest('dialog:not([open])')) continue;
  const closed = node.closest('details:not([open])');  // contenu replie (content-visibility) : seul le resume compte
  if (closed && !(node.matches('summary') && node.parentElement === closed)) continue;
  const rect = node.getBoundingClientRect();
  const style = getComputedStyle(node);
  const box = node.matches('input[type="checkbox"], input[type="radio"]') ? (node.closest('label') || node).getBoundingClientRect() : rect;
  if (!box.width || !box.height || style.visibility === 'hidden') continue;
  out.push(node);
}
return out;
"""

# References ARIA vers des identifiants absents, et identifiants en double.
REFERENCES = """
const problems = [];
const ids = new Map();
for (const node of document.querySelectorAll('[id]')) ids.set(node.id, (ids.get(node.id) || 0) + 1);
for (const [id, count] of ids) if (count > 1) problems.push('id en double : ' + id);
for (const attribute of ['aria-labelledby', 'aria-describedby', 'aria-controls', 'aria-activedescendant', 'for']) {
  for (const node of document.querySelectorAll('[' + attribute + ']')) {
    for (const id of node.getAttribute(attribute).split(/\\s+/).filter(Boolean)) {
      if (!document.getElementById(id)) problems.push(attribute + '=' + id + ' sur ' + node.tagName.toLowerCase() + (node.id ? '#' + node.id : ''));
    }
  }
}
return problems;
"""


@unittest.skipUnless(ENABLED, "FORGE_E2E=1, geckodriver et firefox requis")
class FirefoxAccessibilityTests(acceptance.Common, unittest.TestCase):
    setUpClass = classmethod(base.FirefoxFormTests.setUpClass.__func__)
    tearDownClass = classmethod(base.FirefoxFormTests.tearDownClass.__func__)
    call = classmethod(base.FirefoxFormTests.call.__func__)

    def setUp(self):
        self.cmd("POST", "/window/rect", {"width": 1366, "height": 900})
        type(self).skill_client = base.FakeGh()
        self.load()

    def audit(self, state):
        """Chaque controle visible a un nom accessible ; aucune reference ARIA cassee ni id en double."""
        unnamed = []
        for node in self.js(INTERACTIVE):
            label = self.cmd("GET", "/element/%s/computedlabel" % node[ELEMENT]).strip()
            if not label:
                unnamed.append(self.js("const n = arguments[0]; return n.tagName.toLowerCase() + (n.id ? '#' + n.id : '')"
                                       " + (n.className && typeof n.className === 'string' ? '.' + n.className : '')"
                                       " + (n.name ? '[name=' + n.name + ']' : '')", node))
        with self.subTest(state=state):
            self.assertEqual(unnamed, [], "controles sans nom accessible")
            self.assertEqual(self.js(REFERENCES), [], "references ARIA ou identifiants")

    def test_journey_states_expose_names_and_valid_references(self):
        self.audit("questionnaire vide")
        journey.FirefoxJourneyTests.ready_plan(self)
        self.audit("plan pret")
        self.click('#tree [data-path="README.md"]')
        self.wait("return window.forgeJourney.editor.path() === 'README.md'")
        self.click('#editor .editor-toolbar button')  # recherche ouverte
        self.audit("atelier, fichier ouvert, recherche")
        self.click('#step-list button[data-step="projet"]')
        self.js("document.querySelector('#architecture-box').open = true; document.querySelector('#profile-manage').open = true;"
                " document.querySelector('#protection-box').open = true;")
        self.audit("projet, profils et protection ouverts")
        parity.FirefoxParityTests.validate(self)
        self.js("window.confirm = () => true")
        self.click("#wf-compare")
        self.wait("return !document.querySelector('#wf-comparison').hidden || document.querySelector('#wf-status').textContent.includes('refusée')")
        self.audit("validation et comparaison")
        self.keys((acceptance.CTRL, "k"))
        self.wait("return document.querySelector('#palette').open")
        self.audit("palette ouverte")
        self.assert_no_errors()

    def test_skills_step_exposes_names(self):
        journey.open_v2(self, parity.WEB_DRAFT)
        self.js(acceptance.ERROR_CAPTURE)
        self.click('#step-list button[data-step="skills"]')
        self.click("#skills-search")
        self.wait("return document.querySelectorAll('#skills-candidates [data-skill]').length === 2")
        self.click('[data-skill="webapp-testing"] [data-action="approve"]')
        self.audit("skills : candidats et approbation")
        self.assert_no_errors()


for _name in ("cmd", "find", "js", "click", "wait"):
    setattr(FirefoxAccessibilityTests, _name, getattr(base.FirefoxFormTests, _name))
for _name in ("type_name", "check", "fill_minimal"):
    setattr(FirefoxAccessibilityTests, _name, getattr(journey.FirefoxJourneyTests, _name))
del _name

if __name__ == "__main__":
    unittest.main()
