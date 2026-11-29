#!/usr/bin/env python3
"""Construit le VSIX prive de l'extension VS Code (LT01-03) sans dependance npm.

Un VSIX est une archive ZIP : `[Content_Types].xml`, `extension.vsixmanifest` et le dossier
`extension/` (package.json, sources, README). Seuls ces fichiers de `vscode/` sont inclus : ni
tests, ni fichiers caches, ni dossiers temporaires. Archive reproductible (dates fixes, ordre trie).

Usage : build_vsix.py [--output DOSSIER]   (defaut : .tmp-vsix/ dans le depot, ignore par Git)
"""
import argparse
import json
import sys
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "vscode"
INCLUDED = ("package.json", "README.md", "src", "media")
FIXED_DATE = (2026, 1, 1, 0, 0, 0)
MEDIA = {".json": "application/json", ".js": "application/javascript", ".md": "text/markdown",
         ".css": "text/css", ".svg": "image/svg+xml", ".vsixmanifest": "text/xml"}


def files():
    """Fichiers de l'extension a empaqueter, chemins relatifs tries."""
    found = []
    for name in INCLUDED:
        path = SOURCE / name
        if path.is_dir():
            found += [p for p in path.rglob("*") if p.is_file() and not any(part.startswith(".") for part in p.parts)]
        elif path.is_file():
            found.append(path)
    return sorted(p.relative_to(SOURCE).as_posix() for p in found)


def manifest(package):
    identity = 'Language="en-US" Id=%s Version=%s Publisher=%s' % (
        quoteattr(package["name"]), quoteattr(package["version"]), quoteattr(package["publisher"]))
    return ("<?xml version=\"1.0\" encoding=\"utf-8\"?>\n"
            "<PackageManifest Version=\"2.0.0\" xmlns=\"http://schemas.microsoft.com/developer/vsx-schema/2011\">\n"
            "  <Metadata>\n"
            f"    <Identity {identity} />\n"
            f"    <DisplayName>{escape(package['displayName'])}</DisplayName>\n"
            f"    <Description xml:space=\"preserve\">{escape(package['description'])}</Description>\n"
            "    <Properties>\n"
            f"      <Property Id=\"Microsoft.VisualStudio.Code.Engine\" Value={quoteattr(package['engines']['vscode'])} />\n"
            "    </Properties>\n"
            "  </Metadata>\n"
            "  <Installation><InstallationTarget Id=\"Microsoft.VisualStudio.Code\" /></Installation>\n"
            "  <Dependencies />\n"
            "  <Assets>\n"
            "    <Asset Type=\"Microsoft.VisualStudio.Code.Manifest\" Path=\"extension/package.json\" Addressable=\"true\" />\n"
            "    <Asset Type=\"Microsoft.VisualStudio.Services.Content.Details\" Path=\"extension/README.md\" Addressable=\"true\" />\n"
            "  </Assets>\n"
            "</PackageManifest>\n")


def content_types(paths):
    extensions = sorted({Path(p).suffix for p in paths} | {".vsixmanifest"})
    defaults = "".join(f"<Default Extension={quoteattr(ext)} ContentType={quoteattr(MEDIA[ext])} />" for ext in extensions)
    return ("<?xml version=\"1.0\" encoding=\"utf-8\"?>\n"
            f"<Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\">{defaults}</Types>\n")


def build(output):
    package = json.loads((SOURCE / "package.json").read_text(encoding="utf-8"))
    paths = files()
    unknown = sorted({Path(p).suffix for p in paths} - set(MEDIA))
    if unknown:
        raise ValueError("type de fichier non prevu dans le VSIX : " + ", ".join(unknown))
    output.mkdir(parents=True, exist_ok=True)
    target = output / f"{package['name']}-{package['version']}.vsix"
    entries = [("[Content_Types].xml", content_types(paths).encode("utf-8")),
               ("extension.vsixmanifest", manifest(package).encode("utf-8"))]
    entries += [(f"extension/{p}", (SOURCE / p).read_bytes()) for p in paths]
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries:
            info = zipfile.ZipInfo(name, FIXED_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, data)
    return target


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", default=str(ROOT / ".tmp-vsix"), help="dossier de sortie (defaut .tmp-vsix/)")
    args = parser.parse_args(argv)
    output = Path(args.output).resolve()
    if not output.is_relative_to(ROOT):
        parser.error("le dossier de sortie doit etre dans le depot")
    try:
        print(build(output))
    except (OSError, ValueError, KeyError) as error:
        print(f"erreur: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
