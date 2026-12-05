#!/usr/bin/env python3
"""Export hash-bound, paragraph-addressed text replacements as Word revisions."""
import argparse
from functools import lru_cache
import hashlib
import io
import json
import os
from pathlib import Path
import re
import tempfile
from xml.dom import Node, minidom
from xml.etree import ElementTree as ET
from zipfile import ZipFile

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
MATH = "http://schemas.openxmlformats.org/officeDocument/2006/math"
XML = "http://www.w3.org/XML/1998/namespace"
MAIN = "word/document.xml"
PENDING = re.compile(r"^(ins|del|moveFrom.*|moveTo.*|.*PrChange|sectPrChange|tblGridChange|cellIns|cellDel|cellMerge|numberingChange|customXml(?:Ins|Del|Move).*)$")
RUN_SEPARATORS = {'tab': '\t', 'ptab': '\t', 'br': '\n', 'cr': '\n',
                  'noBreakHyphen': '\u2011', 'softHyphen': '\u00ad'}
OFF = {'0', 'false', 'off'}
UNCERTAIN_STYLE = '\x01'


class ManualEdit(ValueError):
    """The change plan itself is the separate, location-specific fallback."""


def children(node):
    return [x for x in node.childNodes if x.nodeType == Node.ELEMENT_NODE]


def simple(node, *names):
    return node.namespaceURI == W and node.localName in names


def read_style_visibility(package):
    """Resolve ordinary paragraph/character style chains. None results require manual review."""
    if 'word/styles.xml' not in package.namelist():
        return None
    styles = ET.fromstring(package.read('word/styles.xml'))
    w = '{' + W + '}'
    if not any(node.get(w + 'val') not in OFF for node in styles.iter(w + 'vanish')):
        return None
    default = styles.find(f'{w}docDefaults/{w}rPrDefault/{w}rPr/{w}vanish')
    default_hidden = default is not None and default.get(w + 'val') not in OFF
    definitions, defaults = {}, {}
    for style in styles.findall(w + 'style'):
        kind, key = style.get(w + 'type'), style.get(w + 'styleId')
        if style.get(w + 'default', '0') not in OFF:
            defaults[kind] = key
        base = style.find(w + 'basedOn')
        vanish = style.find(f'{w}rPr/{w}vanish')
        definitions[kind, key] = (base.get(w + 'val') if base is not None else None,
                                  vanish.get(w + 'val') not in OFF if vanish is not None else None)

    @lru_cache(maxsize=None)
    def declarations(kind, key):
        key = key or defaults.get(kind)
        seen, flags = set(), []
        while (kind, key) in definitions and key not in seen:
            seen.add(key)
            key, flag = definitions[kind, key]
            if flag is not None:
                flags.append(flag)
        return tuple(flags)

    def visibility(paragraph_style, character_style):
        flags = declarations('paragraph', paragraph_style) + declarations('character', character_style)
        if default_hidden:
            flags = (True,) + flags
        if not any(flags):
            return False
        # Multiple interacting style toggles vary between Word readers.
        return True if len(flags) == 1 else None

    return visibility


def property_node(node, group, name):
    # Paragraph and run property groups precede all content in WordprocessingML.
    properties = next((n for n in node.childNodes if n.nodeType == Node.ELEMENT_NODE), None)
    if properties is not None and simple(properties, group):
        return next((p for p in children(properties) if simple(p, name)), None)
    return None


def hidden_run(run, style_visibility):
    direct = property_node(run, 'rPr', 'vanish')
    if direct is not None:
        return direct.getAttributeNS(W, 'val') not in OFF
    if style_visibility is None:
        return False
    paragraph = run.parentNode
    while paragraph and not simple(paragraph, 'p'):
        paragraph = paragraph.parentNode
    paragraph_style = property_node(paragraph, 'pPr', 'pStyle') if paragraph else None
    character_style = property_node(run, 'rPr', 'rStyle')
    return style_visibility(paragraph_style.getAttributeNS(W, 'val') if paragraph_style else None,
                            character_style.getAttributeNS(W, 'val') if character_style else None)


def plain_run(run, style_visibility=None):
    if not simple(run, 'r') or hidden_run(run, style_visibility) is not False:
        return None
    elements = children(run)
    if [e.localName for e in elements] in (['t'], ['rPr', 't']) and all(e.namespaceURI == W for e in elements):
        return ''.join(c.data for c in elements[-1].childNodes if c.nodeType == Node.TEXT_NODE)
    return None


def fragment(run, value, deleted=False):
    clone = run.cloneNode(True)
    old = children(clone)[-1]
    tag = 'delText' if deleted else 't'
    node = run.ownerDocument.createElementNS(W, f'{old.prefix}:{tag}' if old.prefix else tag)
    node.setAttributeNS(XML, 'xml:space', 'preserve')
    node.appendChild(run.ownerDocument.createTextNode(value))
    clone.replaceChild(node, old)
    return clone


def replace(p, old, new, first_id, depth=0, style_visibility=None):
    # Field codes, cached field results and embedded objects are never editable.
    # A protected object breaks a range even when it has no visible text.
    groups = [[]]
    for element in children(p):
        if simple(element, 'pPr'):
            continue
        markers = element.getElementsByTagNameNS(W, 'fldChar')
        if not depth and not markers:
            value = plain_run(element, style_visibility)
            if value is not None:
                groups[-1].append((element, value))
                continue
        groups.append([])
        for field in markers:
            kind = field.getAttributeNS(W, 'fldCharType')
            depth += (kind == 'begin') - (kind == 'end')
    candidates = [group for group in groups if old in ''.join(value for _, value in group)]
    # All plan anchors refer to the source, including after an earlier proposal
    # has inserted another copy of the text being located.
    display = visible_text(p, accepted=False, style_visibility=style_visibility)
    first_match = display.find(old)
    if first_match < 0 or display.find(old, first_match + 1) >= 0 or len(candidates) != 1:
        raise ManualEdit("text is missing, ambiguous, or crosses a field/object boundary")
    runs = candidates[0]
    entire = ''.join(value for _, value in runs)
    start = entire.find(old)
    end = start + len(old)
    offset = 0
    affected = []
    for run, value in runs:
        stop = offset + len(value)
        if offset < end and start < stop and value:
            affected.append((run, value, max(0, start-offset), min(len(value), end-offset)))
        offset = stop
    first, first_value, left, _ = affected[0]
    last, last_value, _, right = affected[-1]
    styles = {tuple(e.toxml() for e in children(run) if simple(e, 'rPr')) for run, _, _, _ in affected}
    if new and len(styles) != 1:
        raise ManualEdit("replacement crosses different character formats")
    if left:
        p.insertBefore(fragment(first, first_value[:left]), first)
    for i, kind in enumerate(('del', 'ins')):
        if kind == 'ins' and not new:
            continue
        mark = p.ownerDocument.createElementNS(W, 'w:' + kind)
        mark.setAttribute('xmlns:w', W)
        mark.setAttributeNS(W, 'w:id', str(first_id + i))
        mark.setAttributeNS(W, 'w:author', 'Applied Linguistics Editor')
        if kind == 'del':
            for run, value, a, b in affected:
                mark.appendChild(fragment(run, value[a:b], deleted=True))
        else:
            mark.appendChild(fragment(first, new))
        p.insertBefore(mark, first)
    if right < len(last_value):
        p.insertBefore(fragment(last, last_value[right:]), first)
    for run, _, _, _ in affected:
        p.removeChild(run)


def visible_text(node, accepted, style_visibility=None):
    if node.nodeType != Node.ELEMENT_NODE or simple(node, 'del' if accepted else 'ins', 'rPr', 'pPr'):
        return ''
    if simple(node, 'r'):
        hidden = hidden_run(node, style_visibility)
        if hidden is None:
            return UNCERTAIN_STYLE
        if hidden:
            return ''
    if simple(node, 't', 'delText') or (node.namespaceURI == MATH and node.localName == 't'):
        return ''.join(c.data for c in node.childNodes if c.nodeType == Node.TEXT_NODE)
    if simple(node.parentNode, 'r'):
        if simple(node, 'fldChar', 'instrText', 'delInstrText', 'lastRenderedPageBreak'):
            return ''
        # A font glyph, drawing or other opaque run item interrupts the text of
        # its paragraph. The sentinel cannot occur in an edit plan.
        return RUN_SEPARATORS.get(node.localName, '\0') if node.namespaceURI == W else '\0'
    return ''.join(visible_text(child, accepted, style_visibility) for child in children(node))


def paragraph_views(doc, accepted, style_visibility=None):
    """Read the text of each main-story paragraph, including table cells and math."""
    return [visible_text(p, accepted, style_visibility) for p in doc.getElementsByTagNameNS(W, 'p')]


def export(source, plan, destination):
    source, destination = Path(source), Path(destination)
    original = source.read_bytes()
    if hashlib.sha256(original).hexdigest() != plan['source_sha256']:
        raise ValueError("Word source changed; rebuild the plan")
    if destination.exists() or destination.suffix.lower() != '.docx' or source.suffix.lower() != '.docx':
        raise ValueError("Use a new .docx destination and a .docx source")
    edits = plan['edits']
    if not isinstance(edits, list) or not edits:
        raise ValueError("An edit list is required")
    with ZipFile(io.BytesIO(original)) as package:
        names = package.namelist()
        if len(names) != len(set(names)) or MAIN not in names:
            raise ValueError("Unsupported or ambiguous package")
        if any(n.startswith('_xmlsignatures/') for n in names):
            raise ManualEdit("digitally signed package")
        for name in names:
            if not (name.startswith('word/') and name.endswith('.xml')):
                continue
            part = minidom.parseString(package.read(name))
            for e in part.getElementsByTagNameNS(W, '*'):
                if PENDING.fullmatch(e.localName) or simple(e, 'documentProtection'):
                    ancestor = e.parentNode
                    while ancestor and not simple(ancestor, 'p'):
                        ancestor = ancestor.parentNode
                    where = ''
                    if ancestor is not None:
                        where = f" in p{list(part.getElementsByTagNameNS(W, 'p')).index(ancestor)+1}"
                    raise ManualEdit(f"{name} contains {e.localName}{where}; preserve the original review state")
            if name == MAIN:
                doc = part
        paragraphs = doc.getElementsByTagNameNS(W, 'p')
        field_depth = 0
        initial_field_depth = {}
        for e in doc.getElementsByTagName('*'):
            if simple(e, 'p') and field_depth:
                initial_field_depth[e] = field_depth
            if simple(e, 'fldChar'):
                kind = e.getAttributeNS(W, 'fldCharType')
                field_depth += (kind == 'begin') - (kind == 'end')
                if field_depth < 0:
                    raise ManualEdit("unbalanced Word field")
        if field_depth:
            raise ManualEdit("unclosed Word field")
        style_visibility = read_style_visibility(package)
        baseline = paragraph_views(doc, accepted=False, style_visibility=style_visibility)
        expected = list(baseline)
        indexed = []
        for i, edit in enumerate(edits):
            number, old, new = (edit[k] for k in ('paragraph', 'before', 'after'))
            if type(number) != int or not 1 <= number <= len(paragraphs):
                raise ValueError("Invalid 1-based paragraph number")
            if not isinstance(old, str) or not isinstance(new, str) or not old or old == new or re.search(r'[\x00-\x1f]', old + new):
                raise ValueError("Supply a changed single-line text span with a nonempty original")
            text = baseline[number-1]
            if UNCERTAIN_STYLE in text:
                raise ManualEdit(f"p{number}: overlapping hidden-text styles require a display check")
            start = text.find(old)
            if start < 0 or text.find(old, start+1) >= 0:
                raise ManualEdit(f"p{number}: original anchor is absent or ambiguous")
            indexed.append((number, start, start+len(old), i, old, new))
        # Offsets refer to the original. Apply from right to left within each paragraph.
        last_start = {}
        for number, start, end, i, old, new in sorted(indexed, reverse=True):
            if end > last_start.get(number, len(baseline[number-1])):
                raise ManualEdit(f"p{number}: original edits overlap")
            last_start[number] = start
            text = expected[number-1]
            expected[number-1] = text[:start] + new + text[end:]
            p = paragraphs[number - 1]
            ancestor = p.parentNode
            while ancestor and simple(ancestor, 'tc', 'tr', 'tbl'):
                ancestor = ancestor.parentNode
            if not ancestor or not simple(ancestor, 'body'):
                raise ManualEdit(f"p{number}: protected container")
            try:
                replace(p, old, new, 2*i+1, initial_field_depth.get(p, 0), style_visibility)
            except ManualEdit as e:
                raise ManualEdit(f"p{number}: {e}") from e
        encoded = doc.toxml(encoding='UTF-8')
        verified = minidom.parseString(encoded)
        if (paragraph_views(verified, True, style_visibility) != expected
                or paragraph_views(verified, False, style_visibility) != baseline):
            raise ValueError("Revision views differ from the anchored proposal or original")
        with tempfile.NamedTemporaryFile(dir=destination.parent) as temp:
            with ZipFile(temp, 'w') as out:
                out.comment = package.comment
                for info in package.infolist():
                    out.writestr(info, encoded if info.filename == MAIN else package.read(info))
            temp.flush()
            if source.read_bytes() != original:
                raise ValueError("Source changed during export")
            os.link(temp.name, destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('source', 'plan', 'output'):
        parser.add_argument('--' + flag, required=True, type=Path)
    args = parser.parse_args()
    try:
        export(args.source, json.loads(args.plan.read_text()), args.output)
    except ManualEdit as error:
        parser.exit(2, f"Manual Word edits required: {error}. Deliver the anchored plan and Markdown diff.\n")
    except (ValueError, OSError, KeyError) as error:
        parser.exit(1, str(error) + '\n')


if __name__ == '__main__':
    main()
