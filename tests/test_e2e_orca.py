"""Checklist lecteur d'ecran (E18, docs/E18_ACCEPTANCE.md) jouee avec Orca reel sur le parcours v2.

Orca, Firefox et le bus d'accessibilite tournent dans un ecran virtuel prive (Xvfb sans socket fichier ni
verrou) et sur un bus D-Bus d'accessibilite prive (socket abstrait) : rien n'atteint le bureau de
l'utilisateur. Orca est muet : sa parole reste active mais aucun serveur de synthese ne peut demarrer
(socket absent, lancement automatique refuse). Ses annonces sont relues dans son journal de debogage
(lignes `SPEECH OUTPUT`), qui les enregistre avant tout envoi a la synthese. Ses preferences et son
journal restent dans le dossier temporaire de la recette, dans le depot.

Limites : les touches de l'application passent par WebDriver (comme en mode focus d'Orca) ; seules les
commandes propres a Orca (lecture ligne a ligne) passent par le clavier X. Ce n'est pas une ecoute
humaine : la synthese vocale elle-meme n'est pas jouee.

Actif avec FORGE_E2E=1 et FORGE_ORCA=1 (orca, Xvfb, xdotool, dbus-daemon, at-spi2-registryd, geckodriver
et firefox requis). Transcription : FORGE_ORCA_TRANSCRIPT=fichier.json.
"""
import datetime
import json
import os
import re
import shutil
import subprocess
import time
import unittest

from tests import test_e2e_acceptance_firefox as acceptance
from tests import test_e2e_firefox as base
from tests import test_e2e_journey_firefox as journey
from tests import test_e2e_parity_firefox as parity

REGISTRYD = "/usr/libexec/at-spi2-registryd"
A11Y_CONF = "/usr/share/defaults/at-spi2/accessibility.conf"
TOOLS = ("orca", "Xvfb", "xdotool", "dbus-daemon")
ENABLED = (base.ENABLED and os.environ.get("FORGE_ORCA") == "1" and all(shutil.which(t) for t in TOOLS)
           and os.path.exists(REGISTRYD) and os.path.exists(A11Y_CONF))
SPEECH = re.compile(r"^(\d\d:\d\d:\d\d\.\d+) - SPEECH OUTPUT: '(.*?)'(?: voice=\w+)?(?:\{|\s|$)", re.M)
TAB, ENTER, ESCAPE, CTRL, RIGHT, LEFT, DOWN = "", "", "", "", "", "", ""


class PrivateDesktop:
    """Ecran virtuel, bus d'accessibilite et Orca muet, arretes par PID."""

    def __init__(self, root):
        self.root, self.processes = root, []
        self.log = os.path.join(root, "orca.log")
        self.display = ":%d" % (90 + os.getpid() % 9)
        # Nom en /tmp/dbus-* : seul motif de socket abstrait d'accessibilite admis par le profil AppArmor du
        # snap Firefox. Socket abstrait : aucun fichier n'est cree dans /tmp.
        self.bus = "unix:abstract=/tmp/dbus-forge-orca-%d" % os.getpid()
        # Parole active (Orca ne presente les zones dynamiques que si elle l'est) mais sans synthese :
        # speech-dispatcher vise un socket absent et son lancement automatique echoue (/bin/false).
        self.env = dict(os.environ, DISPLAY=self.display, AT_SPI_BUS_ADDRESS=self.bus, GNOME_ACCESSIBILITY="1",
                        GDK_BACKEND="x11", MOZ_ENABLE_WAYLAND="0", WAYLAND_DISPLAY="",
                        SPEECHD_ADDRESS="unix_socket:" + os.path.join(root, "aucun-speechd.sock"),
                        SPEECHD_CMD="/bin/false")

    def spawn(self, *command):
        out = open(os.path.join(self.root, os.path.basename(command[0]) + ".out"), "wb")
        self.processes.append(subprocess.Popen(command, env=self.env, stdout=out, stderr=subprocess.STDOUT))
        out.close()
        time.sleep(1)
        if self.processes[-1].poll() is not None:
            raise RuntimeError("%s arrete au demarrage" % command[0])

    def start(self):
        self.spawn("Xvfb", self.display, "-screen", "0", "1366x900x24", "-nolisten", "tcp", "-nolisten", "unix",
                   "-nolock")
        self.spawn("dbus-daemon", "--config-file=" + A11Y_CONF, "--address=" + self.bus, "--nofork")
        self.spawn(REGISTRYD, "--use-gnome-session=false")
        prefs = os.path.join(self.root, "orca-prefs")
        os.makedirs(prefs, exist_ok=True)
        # Ni lecture ni resume de la page a son chargement : ils recouvriraient les annonces des points suivants.
        quiet = {"sayAllOnLoad": False, "pageSummaryOnLoad": False}
        with open(os.path.join(prefs, "user-settings.conf"), "w", encoding="utf-8") as handle:
            json.dump({"general": dict(quiet), "pronunciations": {}, "keybindings": {}, "profiles": {"default": dict(
                quiet, profile=["Default", "default"], pronunciations={}, keybindings={})}}, handle)
        self.spawn("orca", "-d", "braille", "-d", "main-window", "-u", prefs,
                   "--debug-file", self.log)
        self.wait_quiet()

    def speech_server(self):
        """Ligne du journal indiquant le serveur de synthese retenu (attendu : aucun)."""
        with open(self.log, "rb") as handle:
            found = re.findall(rb"SPEECH: (Using speech server factory: \S+|Not available)", handle.read())
        return [item.decode() for item in found]

    def stop_orca(self):
        """Arrete Orca seul : son journal, tamponne, n'est complet qu'a sa fermeture."""
        orca = self.processes[-1]
        if orca.poll() is None:
            orca.terminate()
            try:
                orca.wait(15)
            except subprocess.TimeoutExpired:
                orca.kill()
                orca.wait(5)

    def stop(self):
        for process in reversed(self.processes):
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(5)

    def wait_quiet(self, timeout=10):
        """Attend le demarrage d'Orca (premiere ecriture de son journal)."""
        deadline = time.time() + timeout
        while time.time() < deadline and not (os.path.exists(self.log) and os.path.getsize(self.log)):
            time.sleep(0.2)
        time.sleep(2)

    def speech(self):
        """Annonces horodatees du journal complet (apres stop_orca)."""
        with open(self.log, "rb") as handle:
            text = handle.read().decode("utf-8", "replace")
        return [(m.group(1), m.group(2).strip()) for m in SPEECH.finditer(text) if m.group(2).strip()]

    def key(self, *keys):
        """Touches X reelles (commandes propres a Orca, mode navigation)."""
        subprocess.run(["xdotool", "key", "--delay", "150", *keys], env=self.env, check=True, timeout=20)


@unittest.skipUnless(ENABLED, "FORGE_E2E=1, FORGE_ORCA=1, Orca, Xvfb, xdotool et geckodriver requis")
class OrcaChecklistTests(acceptance.Common, unittest.TestCase):
    FIREFOX_ARGS = ()
    call = classmethod(base.FirefoxFormTests.call.__func__)

    @classmethod
    def setUpClass(cls):
        root = os.environ.get("FORGE_E2E_TMP") or os.path.join(os.getcwd(), ".tmp-e2e")
        os.makedirs(root, exist_ok=True)
        cls.orca_root = os.path.realpath(__import__("tempfile").mkdtemp(prefix="forge-orca-", dir=root))
        cls.desktop = PrivateDesktop(cls.orca_root)
        cls.transcript = {}
        try:
            cls.desktop.start()
            cls.GECKODRIVER_ENV = {k: cls.desktop.env[k] for k in (
                "DISPLAY", "AT_SPI_BUS_ADDRESS", "GNOME_ACCESSIBILITY", "GDK_BACKEND", "MOZ_ENABLE_WAYLAND",
                "WAYLAND_DISPLAY")}
            base.FirefoxFormTests.setUpClass.__func__(cls)
        except Exception:
            cls.desktop.stop()
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            base.FirefoxFormTests.tearDownClass.__func__(cls)
        finally:
            cls.desktop.stop()
            target = os.environ.get("FORGE_ORCA_TRANSCRIPT")
            if target:
                with open(target, "w", encoding="utf-8") as handle:
                    json.dump(cls.transcript, handle, ensure_ascii=False, indent=1)
                if os.path.exists(cls.desktop.log):
                    shutil.copy(cls.desktop.log, target + ".orca.log")
            shutil.rmtree(cls.orca_root, ignore_errors=True)

    def setUp(self):
        self.cmd("POST", "/window/rect", {"width": 1366, "height": 900})

    def act(self, point, action, settle=2.5):
        """Joue une action ; ses annonces sont celles horodatees jusqu'a l'action suivante."""
        self.marks.append((datetime.datetime.now().strftime("%H:%M:%S.%f"), point))
        action()
        time.sleep(settle)  # evenements d'accessibilite publies apres le rendu, puis traites par Orca

    def collect(self):
        """Arrete Orca et range chaque annonce sous le point en cours a son heure."""
        self.desktop.stop_orca()
        heard = {point: [] for _, point in self.marks}
        for stamp, text in self.desktop.speech():
            current = [point for start, point in self.marks if start <= stamp]
            if current:
                heard[current[-1]].append(text)
        self.transcript.update(heard)
        return {point: " | ".join(lines) for point, lines in heard.items()}

    def orca_reset(self):
        """Touche reelle sans effet (ni modificateur ni navigation) : Orca oublie sa derniere commande (sinon il ignore le focus suivant)."""
        self.desktop.key("Pause")

    def focus(self, css):
        self.js("document.querySelector(arguments[0]).focus()", css)

    def press(self, css, *keys):
        self.focus(css)
        self.keys(*keys)

    # --- Points 1 a 14 de la checklist -------------------------------------------------
    def test_checklist(self):
        self.marks = []
        try:
            self.play()
        finally:
            heard = self.collect()
        self.assertEqual(self.desktop.speech_server(), ["Not available"] * len(self.desktop.speech_server()))
        expected = {
            "01 titre": ["Forge-my-Project", "document web"],
            "01 lien d'evitement": ["Aller au questionnaire lien"],
            "01 lien d'evitement active": ["étape 1 : projet"],
            "02 rail": ["Panneau Étapes bouton à deux états pressé"],
            "02 rail bascule": ["non pressé"],
            "02 rail retour": ["pressé"],
            "03 progression": ["étape(s) complète(s)", "sur 5 applicable(s)"],
            "04 nom": ["Nom du projet zone de saisie"],
            "04 radio": ["outil en ligne de commande", "non sélectionné bouton radio"],
            "04 radio cochee": ["sélectionné bouton radio"],
            "04 etape suivante": ["étape 2 : langages et environnement en-tête"],
            "04 case": ["Python case à cocher non cochée"],
            "04 case cochee": ["Python case à cocher cochée"],
            "05 retrait": ["Retiré car la condition n'est plus remplie : pytest"],
            "06 apercu a jour": ["Aperçu à jour"],
            "06 apercu perime": ["Aperçu à jour"],
            "07 onglet plan": ["Plan onglet de page"],
            "07 onglet resume": ["Résumé onglet de page"],
            "07 onglet plan retour": ["Plan onglet de page"],
            "08 separateur": ["séparateur vertical Largeur du panneau Étapes"],
            "09 palette": ["Commandes disponibles Liste"],
            "09 palette echap": ["Commandes bouton"],
            "10 editeur": ["Contenu du fichier sélectionné zone de saisie", "pyproject.toml Ligne 1, colonne 1"],
            "10 modification": ["modifié"],
            "10 resultats": ["1 sur "],
            "11 diagnostic": ["Aller à : description bouton", "[AVERTISSEMENT] Description vide"],
            "11 aller a": ["Description (facultative) zone de saisie"],
            "12 sauvegarde": ["Réponses sauvegardées automatiquement"],
            "12 import refuse": ["Import refusé : le fichier n'est pas un JSON valide"],
            "13 recherche": ["2 skill(s) candidat(s)"],
            "13 candidat reconnu": ["Approuver webapp-testing bouton", "source reconnue", "En attente de décision"],
            "13 candidat non reconnu": ["Refuser react-helper bouton", "source non reconnue"],
            "13 approbation": ["Skill « webapp-testing » approuvé au commit"],
            "13 refus": ["Skill « react-helper » refusé : il ne sera pas copié"],
            "14 validation": ["Valider les fichiers ] bouton", "Contenus validés"],
            "14 comparaison": ["Comparer avec la destination ] bouton", "Comparaison"],
        }
        if self.compared:
            expected["14 confirmation"] = ["J'ai relu les décisions et je confirme l'écriture case à cocher"]
        for point, fragments in expected.items():
            for fragment in fragments:
                with self.subTest(point=point, fragment=fragment):
                    self.assertIn(fragment, heard.get(point, ""))
        # Etat intermediaire : la zone etant atomique, Orca lit son contenu au moment ou il la traite ; un
        # « perime » vite remplace peut donc etre saute a un changement donne, mais doit etre entendu.
        self.assertIn("Aperçu périmé", " | ".join(heard.values()))
        self.assertTrue(self.focus_kept, "l'apercu a vole le focus")
        self.assertEqual(self.validate_focus, "wf-validate")  # focus rendu apres l'appel serveur
        self.assertRegex(self.splitter_text, r"^\d+ pixels$")  # valeur exposee ; Orca 42 ne la lit pas

    def play(self):
        a = self.act
        # Au chargement, Orca lit toute la page ; une touche reelle l'interrompt avant le point suivant.
        a("01 titre", lambda: (journey.open_v2(self), time.sleep(2), self.orca_reset()))
        a("01 lien d'evitement", lambda: self.keys(TAB))
        a("01 lien d'evitement active", lambda: self.keys(ENTER))
        a("02 rail", lambda: self.focus('.rail-item[data-toggle="navigation"]'))
        a("02 rail bascule", lambda: self.keys(" "))
        a("02 rail retour", lambda: self.keys(" "))
        # Lecture d'Orca (touches X) : titre suivant, puis deux lignes.
        a("03 progression", lambda: (self.desktop.key("h", "Down", "Down"), self.orca_reset()), settle=4)
        a("04 nom", lambda: self.focus("#q-name"))
        a("04 saisie", lambda: self.type_text("demo-orca"))
        a("04 radio", lambda: self.focus('input[name="q-type"][value="cli"]'))
        a("04 radio cochee", lambda: self.keys(" "))
        a("04 etape suivante", lambda: self.press("#next", ENTER))
        a("04 case", lambda: self.focus('input[name="q-tech"][value="python"]'))
        a("04 case cochee", lambda: self.keys(" "))
        self.press("#next", ENTER)
        self.press('input[name="q-tech"][value="pytest"]', " ")
        self.press("#prev", ENTER)
        a("05 retrait", lambda: self.press('input[name="q-tech"][value="python"]', " "))
        self.keys(" ")  # Python recoche ; Pytest reste retire
        self.press("#next", ENTER)
        self.press('input[name="q-tech"][value="pytest"]', " ")
        self.js("window.forgeJourney.state.answers.agents = ['claude'];")
        a("06 apercu a jour", lambda: (self.press('input[name="q-tech"][value="ruff"]', " "),
                                       self.wait("return window.forgeJourney.state.validation === 'valid'")), settle=4)
        a("06 apercu perime", lambda: (self.keys(" "),
                                       self.wait("return window.forgeJourney.state.validation === 'valid'")), settle=4)
        self.focus_kept = self.active("el.name === 'q-tech' && el.value === 'ruff'")
        self.keys(" ")
        self.wait("return window.forgeJourney.state.validation === 'valid'")
        a("07 onglet plan", lambda: self.focus("#tab-plan"))
        a("07 onglet resume", lambda: self.keys(RIGHT))
        a("07 onglet plan retour", lambda: self.keys(LEFT))
        a("08 separateur", lambda: self.focus('.splitter[data-splitter="navigation"]'))
        a("08 separateur fleche", lambda: self.keys(RIGHT))
        self.splitter_text = self.js("return document.querySelector('.splitter[data-splitter=\"navigation\"]')"
                                     ".getAttribute('aria-valuetext')")
        a("09 palette", lambda: self.press("#shell-palette", (CTRL, "k")))
        a("09 palette option", lambda: self.keys(DOWN))
        a("09 palette echap", lambda: self.keys(ESCAPE))
        a("10 fichier", lambda: self.press('#tree button[data-path="pyproject.toml"]', ENTER))
        a("10 editeur", lambda: self.focus("#content"))
        a("10 modification", lambda: self.keys("\ue010", "#"))  # Fin, puis un caractere
        self.focus("#close-tab")
        a("10 editeur modifie", lambda: self.focus("#content"))
        a("10 recherche", lambda: self.keys((CTRL, "f")))
        a("10 resultats", lambda: self.type_text("name"))
        self.keys(ESCAPE)
        a("11 diagnostic", lambda: self.focus('#diagnostics-panel [data-code="description-empty"] .diag-go'))
        a("11 aller a", lambda: self.keys(ENTER))
        a("12 sauvegarde", lambda: self.type_text("Projet de recette Orca"), settle=4)
        a("12 import refuse", lambda: self.import_file("{pas du json"))
        self.import_alert = self.text("#answers-alert")
        self.transcript["_alerte import"] = [self.import_alert]
        journey.open_v2(self, parity.WEB_DRAFT)
        time.sleep(2)
        self.orca_reset()
        self.go_to("skills")
        a("13 recherche", lambda: (self.click("#skills-search"), self.wait(
            "return document.querySelectorAll('#skills-candidates [data-skill]').length === 2")), settle=4)
        a("13 candidat reconnu", lambda: self.focus('[data-skill="webapp-testing"] [data-action="approve"]'))
        a("13 approbation", lambda: self.keys(ENTER))
        a("13 candidat non reconnu", lambda: self.focus('[data-skill="react-helper"] [data-action="refuse"]'))
        a("13 refus", lambda: self.keys(ENTER))
        self.wait("return window.forgeJourney.state.validation === 'valid'")
        if self.js("return document.querySelector('#wf-ack') !== null"):
            self.press("#wf-ack", " ")
        a("14 validation", lambda: (self.press("#wf-validate", ENTER), self.wait(
            "return document.querySelector('#wf-validated').textContent.includes('validé(s)')")), settle=4)
        self.validate_focus = self.active("el.id")  # focus rendu au bouton apres l'appel
        self.js("const d = document.querySelector('#wf-destination'); d.value = arguments[0];"
                "d.dispatchEvent(new Event('input', {bubbles: true}))", os.path.join(self.write_root, "demo-orca"))
        # Destination dans le depot (recette locale) : comparaison refusee par le serveur, refus annonce.
        a("14 comparaison", lambda: (self.press("#wf-compare", ENTER), self.wait(
            "return !document.querySelector('#wf-comparison').hidden"
            " || document.querySelector('#wf-status').textContent.includes('interdite')")), settle=4)
        self.compared = self.js("return !document.querySelector('#wf-comparison').hidden")
        if self.compared:
            a("14 confirmation", lambda: self.focus("#wf-confirm"))
            self.keys(" ")
            self.js("window.confirm = () => true")  # boite native non pilotable via WebDriver
            a("14 ecriture", lambda: self.press("#wf-write", ENTER), settle=5)
        # Remplissage : le journal d'Orca est tamponne et sa fin se perd a l'arret ; quelques evenements de
        # plus poussent les annonces du dernier point dans le fichier.
        a("99 remplissage", lambda: [self.focus(css) for css in ("#prev", "#next", "#tab-plan", "#shell-theme")], settle=3)


for _name in ("cmd", "find", "js", "click", "wait"):
    setattr(OrcaChecklistTests, _name, getattr(base.FirefoxFormTests, _name))
for _name in ("type_name", "check", "fill_minimal"):
    setattr(OrcaChecklistTests, _name, getattr(journey.FirefoxJourneyTests, _name))
for _name in ("text", "go_to", "import_file", "reload_keeping_draft"):
    setattr(OrcaChecklistTests, _name, getattr(parity.FirefoxParityTests, _name))
del _name

if __name__ == "__main__":
    unittest.main()
