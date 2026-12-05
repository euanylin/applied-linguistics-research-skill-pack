"""Synthetic technical regressions. Application evidence is recorded separately."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from xml.dom import minidom
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from word_revisions import export, replace, ManualEdit, MAIN, W
from zotero_evidence import match

BASE = ROOT / 'tests/results/stage3-technical'
CASE = BASE / 'case'
TAG = '{' + W + '}'
MATH = '{http://schemas.openxmlformats.org/officeDocument/2006/math}'


def projected_paragraphs(path, decision='accept'):
    def visible(e):
        if e.tag == TAG + ('del' if decision == 'accept' else 'ins'):
            return ''
        if e.tag in (TAG+'t', TAG+'delText', MATH+'t'):
            return e.text or ''
        return ''.join(visible(child) for child in e)
    with ZipFile(path) as package:
        return [visible(p) for p in ET.fromstring(package.read(MAIN)).iter(TAG+'p')]


class WordTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'proposal.docx'
        self.src = CASE/'original.docx'
        self.plan = json.loads((CASE/'word-plan.json').read_text())

    def test_export_views_and_unchanged_complex_objects(self):
        original = projected_paragraphs(self.src)
        expected = original.copy()
        for edit in self.plan['edits']:
            index = edit['paragraph'] - 1
            expected[index] = expected[index].replace(edit['before'], edit['after'])
        export(self.src, self.plan, self.path)
        self.assertEqual(projected_paragraphs(self.path), expected)
        self.assertEqual(projected_paragraphs(self.path, 'reject'), original)
        with ZipFile(self.src) as a, ZipFile(self.path) as b:
            self.assertEqual(a.namelist(), b.namelist())
            for name in a.namelist():
                if name != MAIN:
                    self.assertEqual(a.read(name), b.read(name))
            for tag in (MATH+'oMath', TAG+'tbl', TAG+'fldSimple', TAG+'pPr', TAG+'footnoteReference'):
                first = ET.fromstring(a.read(MAIN)).findall('.//'+tag)
                second = ET.fromstring(b.read(MAIN)).findall('.//'+tag)
                self.assertTrue(first)
                self.assertEqual(list(map(ET.tostring, first)), list(map(ET.tostring, second)))

    def test_preexisting_changes_preserved(self):
        original = CASE/'prior-review.docx'
        plan = json.loads((CASE/'prior-review-plan.json').read_text())
        before = original.read_bytes()
        with self.assertRaisesRegex(ManualEdit, 'document.xml contains'):
            export(original, plan, self.path)
        self.assertEqual(original.read_bytes(), before)
        self.assertFalse(self.path.exists())

    def test_source_hash_and_output_collision(self):
        self.plan['source_sha256'] = 'stale'
        with self.assertRaisesRegex(ValueError, 'changed'):
            export(self.src, self.plan, self.path)
        self.plan['source_sha256'] = hashlib.sha256(self.src.read_bytes()).hexdigest()
        self.path.write_bytes(b'previous')
        with self.assertRaisesRegex(ValueError, 'destination'):
            export(self.src, self.plan, self.path)
        self.assertEqual(self.path.read_bytes(), b'previous')

    def test_spanning_formatted_runs(self):
        def paragraph(style):
            return minidom.parseString(f'<w:p xmlns:w="{W}"><w:r><w:rPr><w:b/></w:rPr><w:t>old </w:t></w:r><w:r><w:rPr>{style}</w:rPr><w:t>text.</w:t></w:r></w:p>').documentElement
        p = paragraph('<w:b/>')
        replace(p, 'old text', 'new', 1)
        self.assertEqual(len(p.getElementsByTagNameNS(W, 'delText')), 2)
        self.assertEqual(len(p.getElementsByTagNameNS(W, 'ins')[0].getElementsByTagNameNS(W, 'b')), 1)
        with self.assertRaisesRegex(ManualEdit, 'different character'):
            replace(paragraph('<w:i/>'), 'old text', 'new', 1)

    def test_field_or_invalid_anchor_returns_no_partial_export(self):
        for paragraph, before in [(20, 'Tavakoli'), (15, 't=2'), (12, 'wrong anchor')]:
            with self.subTest(p=paragraph):
                plan = dict(self.plan, edits=self.plan['edits']+[dict(paragraph=paragraph,before=before,after='changed')])
                with self.assertRaises(ManualEdit):
                    export(self.src, plan, self.path)
                self.assertFalse(self.path.exists())

    def test_two_disjoint_edits_in_one_paragraph(self):
        edits = [dict(paragraph=17,before='proves',after='suggests'),dict(paragraph=17,before='higher',after='greater')]
        export(self.src,self.plan | {'edits':edits},self.path)
        self.assertEqual(projected_paragraphs(self.path)[16], 'The difference suggests that fewer repairs indicate greater speaking proficiency.')
        self.assertEqual(projected_paragraphs(self.path,'reject'),projected_paragraphs(self.src))

    def test_swapped_counts_use_original_anchors_in_either_plan_order(self):
        src = self.path.parent / 'synthetic-attendance.docx'
        sentence = 'Synthetic attendance. Morning: 12; afternoon: 18.'
        with ZipFile(self.src) as original, ZipFile(src, 'w') as package:
            for item in original.infolist():
                data = original.read(item)
                if item.filename == MAIN:
                    doc = minidom.parseString(data)
                    title = doc.getElementsByTagNameNS(W, 't')[0]
                    title.firstChild.data = sentence
                    data = doc.toxml(encoding='UTF-8')
                package.writestr(item, data)
        sha = hashlib.sha256(src.read_bytes()).hexdigest()
        edits = [dict(paragraph=1, before='12', after='18'), dict(paragraph=1, before='18', after='12')]
        baseline = projected_paragraphs(src)
        for i, order in enumerate((edits, edits[::-1])):
            with self.subTest(order=i):
                dest = self.path.parent / f'proposal-{i}.docx'
                export(src, dict(source_sha256=sha, edits=order), dest)
                self.assertEqual(projected_paragraphs(dest), ['Synthetic attendance. Morning: 18; afternoon: 12.', *baseline[1:]])
                self.assertEqual(projected_paragraphs(dest, 'reject'), baseline)
                self.assertEqual(hashlib.sha256(src.read_bytes()).hexdigest(), sha)

    def test_cell_and_empty_replacement(self):
        self.plan['edits'] = [dict(paragraph=6,before='Local ',after='')]
        export(self.src, self.plan, self.path)
        self.assertEqual(projected_paragraphs(self.path)[5], 'band')
        self.assertEqual(projected_paragraphs(self.path, 'reject')[5], 'Local band')


class ZoteroTests(unittest.TestCase):
    def test_citation_and_reference_respect_physical_line_boundaries(self):
        anchor, title = 'Lin (2023a)', 'Synthetic data'
        ref = 'Lin, P. (2023a). Synthetic data.'
        text = 'Synthetic header\u2028same line\r\n' + anchor + '\r' + ref
        item = dict(key='SYNTH', authors=['Lin'], date='2023', doi='', title=title, pdfs=[])
        req = dict(line=2, citation=anchor, first_author='Lin', year_label='2023a', title=title, reference_line=ref)
        self.assertEqual(match(text, req, [item])['citation_match'], 'matched')
        with self.assertRaises(ValueError):
            match(text, req | {'line': 3}, [item])
        with self.assertRaisesRegex(ValueError, 'reference line'):
            match(text.replace('\r' + ref, '\u2028' + ref), req, [item])

    def setUp(self):
        z = BASE/'zotero'
        self.items = json.loads((z/'selected.json').read_text())
        self.requests = json.loads((z/'control-requests.json').read_text())
        self.text = (z/'controls.md').read_text()

    def test_suffix_duplicate_ambiguity_absent_attachment(self):
        a,b,c,d = [match(self.text, r, self.items) for r in self.requests]
        self.assertTrue(a['duplicate_records'])
        self.assertEqual([p['key'] for p in a['attachments']], ['39YY27PI'])
        self.assertEqual(b['candidate_keys'], ['G5VS78J9'])
        self.assertEqual((c['citation_match'],c['attachments']), ('unverified',[]))
        self.assertEqual((d['citation_match'],d['attachments']), ('matched',[]))
        self.assertTrue(all(x['support_level']=='unverified' for x in (a,b,c,d)))

    def test_bad_reference_or_location(self):
        a = self.requests[0]
        for change in [dict(line=4),dict(reference_line=self.requests[1]['reference_line']),dict(year_label='2023')]:
            with self.assertRaises(ValueError):
                match(self.text, a|change, self.items)

    def test_explicit_coauthors_identify_the_work_and_its_attachment(self):
        def item(key, names):
            return dict(key=key, authors=names, date='2023', title='Synthetic ' + key,
                        doi=None, pdfs=[{'key': key + '-PDF'}])

        selected = [item('PAIR', ['Smith', 'Jones']), item('OTHER', ['Smith', 'Lee']),
                    item('THREE', ['Smith', 'Jones', 'Lee']), item('NOAUTH', [])]
        selected.append(dict(item('HAN', ['王', '李']), citation_names=['王明', '李敏']))
        selected.append(item('GROUP', ['Research and Development Group', 'de Groot']))
        selected.append(item('SOLO', ['Chan']))
        selected.append(item('SOLOHAN', ['陈平']))
        for author, citation, keys in [
                ('Smith', 'Smith and Jones (2023)', ['PAIR']),
                ('Smith', '(Smith & Lee, 2023)', ['OTHER']),
                ('Smith', 'Smith, Jones, and Lee (2023)', ['THREE']),
                ('Smith', 'Smith, Jones, et al. (2023)', ['THREE']),
                ('Smith', 'Smith and Chan (2023)', []),
                ('Smith', 'Smith and Jo (2023)', []),
                ('Smith', 'Smith and Joneson (2023)', []),
                ('Lee', 'Lee and Smith (2023)', []),
                ('Chan', 'Chan et al. (2023)', []),
                ('陈平', '陈平等（2023）', []),
                ('Research and Development Group', 'Research and Development Group & de Groot (2023)', ['GROUP']),
                ('王明', '王明和李敏（2023）', ['HAN']),
                ('王明', '王明与李敏（2023）', ['HAN']),
                ('王明', '（王明、李敏，2023）', ['HAN']),
                ('王明', '王明和李华（2023）', [])]:
            with self.subTest(citation=citation):
                result = match(citation, dict(line=1, citation=citation, first_author=author,
                                              year_label='2023'), selected)
                self.assertEqual(result['candidate_keys'], keys)
                self.assertEqual(result['citation_match'], 'matched' if keys else 'unverified')
                self.assertEqual(result['attachments'], [{'key': key + '-PDF'} for key in keys])
                self.assertEqual((result['source_identity'], result['support_level']), ('unverified', 'unverified'))
                if citation in ('Smith and Chan (2023)', '王明和李华（2023）'):
                    self.assertIn('printed author list', result['reason'])

    def test_conflicting_duplicate_metadata_and_unmapped_suffix(self):
        altered = [self.items[0], self.items[1]|{'title':'Different article title'}]
        self.assertEqual(match(self.text,self.requests[0],altered)['citation_match'], 'unverified')
        req = dict(self.requests[0])
        req.pop('doi')
        self.assertEqual(match(self.text,req,self.items[:1])['citation_match'], 'unverified')

    def test_printed_solo_author_and_complete_name_and_year(self):
        solo = dict(key='SOLO', authors=['Lee'], date='2024', title='Synthetic study',
                    doi='10.1234/solo', pdfs=[{'key': 'SOLO-PDF'}])
        pair = dict(solo, key='PAIR', authors=['Lee', 'Chan'], pdfs=[{'key': 'PAIR-PDF'}])
        req = dict(line=1, citation='Lee (2024)', first_author='Lee', year_label='2024')
        for line in ('See Lee (2024).', '参见Lee (2024)的研究。'):
            self.assertEqual(match(line, req, [pair, solo])['attachments'], solo['pdfs'])
        self.assertEqual(match(req['citation'], req, [pair])['attachments'], [])
        for line in ('McLee (2024)', 'Smith-Lee (2024)', 'O’Lee (2024)'):
            with self.subTest(line=line), self.assertRaisesRegex(ValueError, 'author name'):
                match(line, req, [solo])
        for printed in ('2024a', '20245'):
            with self.subTest(printed=printed), self.assertRaisesRegex(ValueError, 'year'):
                match(f'(Lee, {printed})', req | {'citation': 'Lee, 2024'}, [solo])
        ref = 'Leeman, J., and Lee, R. (2024). Synthetic study.'
        with self.assertRaisesRegex(ValueError, 'printed first author'):
            match(req['citation'] + '\n' + ref, req | {'reference_line': ref, 'title': solo['title']}, [solo])

    def test_suffix_disambiguation_uses_whole_title_or_doi(self):
        item = dict(key='SOLO', authors=['Lee'], date='2024', title='Feedback', doi='10.1234/synthetic',
                    pdfs=[{'key':'SOLO-PDF'}])
        anchor = 'Lee (2024b)'
        req = dict(line=1, citation=anchor, first_author='Lee', year_label='2024b')
        for field, tail, valid in [('title', 'Feedback. Journal.', True),
                                   ('title', 'More feedback. Journal.', False),
                                   ('title', 'Feedback across tasks. Journal.', False),
                                   ('title', 'Feedback: Evidence and limits. Journal.', False),
                                   ('doi', 'Other. https://doi.org/10.9876/part/10.1234/synthetic', False),
                                   ('doi', 'Feedback. https://doi.org/10.1234/synthetic.', True),
                                   ('doi', 'Feedback. doi:10.1234/synthetic', True)]:
            ref = 'Lee, T. (2024b). ' + tail
            args = (anchor + '\n' + ref, req | {'reference_line': ref, field: item[field]}, [item])
            with self.subTest(field=field, tail=tail):
                if valid:
                    self.assertEqual(match(*args)['attachments'], item['pdfs'])
                else:
                    with self.assertRaisesRegex(ValueError, 'identifier/title'):
                        match(*args)

    def test_compound_names_accents_and_reference_title_boundaries(self):
        def check(author, printed, reference_author, printed_title, *, field='title', title='Listening windows'):
            item = dict(key='SYNTH', authors=[author], date='2021', title=title, doi='10.1234/test',
                        pdfs=[{'key':'SYNTH-PDF'}])
            citation = f'{printed} (2021b)'
            ref = f'{reference_author}, I. (2021b). {printed_title} Journal. https://doi.org/10.1234/test'
            req = dict(line=1, citation=citation, first_author=author, year_label='2021b',
                       reference_line=ref, **{field:item[field]})
            return match(citation + '\n' + ref, req, [item])

        for full in ('Vale-Santos', 'Vale‑Santos', 'Vale’Rosa', 'Vale Santos', 'Vale\u0301'):
            for field in ('title', 'doi'):
                with self.subTest(full=full, field=field), self.assertRaisesRegex(ValueError, 'printed first author'):
                    check('Vale', 'Vale', full, 'Listening windows.', field=field)
        for author, printed in [('Vale-Santos', 'Vale-Santos'), ('D’Arcy', 'D’Arcy'),
                                ('García', 'Garci\u0301a'), ('王明', '王明')]:
            with self.subTest(author=author):
                self.assertEqual(check(author, printed, printed, 'Listening\u00a0 windows.')['citation_match'], 'matched')
        self.assertEqual(check('Vale', 'Vale', 'Vale', 'Listening windows?', title='Listening windows?')['citation_match'], 'matched')
        for wrong in ('Listening windows.extend', 'Pre.Listening windows.', 'Listening windows: A second test.'):
            with self.subTest(wrong=wrong), self.assertRaisesRegex(ValueError, 'identifier/title'):
                check('Vale', 'Vale', 'Vale', wrong)

    def test_parenthetical_or_narrative_coauthor_is_not_a_standalone_work(self):
        paper = dict(key='SYNTH', authors=['Vale'], date='2021', title='Synthetic', doi='', pdfs=[{'key':'PDF'}])
        for line, anchor in [('(Santos & Vale, 2021)', 'Vale, 2021'), ('(Santos, Vale, 2021)', 'Vale, 2021'),
                             ('Santos and Vale (2021)', 'Vale (2021)'), ('（张立与Vale，2021）', 'Vale，2021')]:
            with self.subTest(line=line), self.assertRaisesRegex(ValueError, 'first printed author'):
                match(line, dict(line=1, citation=anchor, first_author='Vale', year_label='2021'), [paper])
        for line, anchor in [('Gray (2020) and Vale (2021)', 'Vale (2021)'),
                             ('(see, e.g., Vale, 2021)', 'Vale, 2021'), ('(Gray, 2020; Vale, 2021)', 'Vale, 2021')]:
            with self.subTest(line=line):
                req = dict(line=1, citation=anchor, first_author='Vale', year_label='2021')
                self.assertEqual(match(line, req, [paper])['attachments'], paper['pdfs'])

    def test_chinese_lead_in_and_narrative_author_order(self):
        solo = dict(key='SOLO', authors=['王明'], date='2021', title='Synthetic', doi=None, pdfs=[{'key':'S'}])
        pair = dict(solo, key='PAIR', authors=['李红', '王明'], pdfs=[{'key':'P'}])
        def attachments(line, anchor, author='王明'):
            request = dict(line=1, citation=anchor, first_author=author, year_label='2021')
            return match(line, request, [solo, pair])['attachments']

        for phrase in ('例如，', '参见，', 'See, ', ''):
            line = f'已有报道（{phrase}王明，2021；陈林，2020）。'
            self.assertEqual(attachments(line, '王明，2021'), solo['pdfs'])
        for separator in ('与', '和', '、'):
            citation = f'李红{separator}王明（2021）'
            self.assertEqual(attachments(citation, citation, '李红'), pair['pdfs'])
            with self.assertRaisesRegex(ValueError, 'first printed author'):
                attachments(citation, '王明（2021）')
        self.assertEqual(attachments('李红（2020）与王明（2021）的研究', '王明（2021）'), solo['pdfs'])
        self.assertEqual(attachments('本研究的结果与王明（2021）一致。', '王明（2021）'), solo['pdfs'])
        full_name = dict(solo, key='OTHER', authors=['刘王明'], pdfs=[{'key':'F'}])
        short = dict(line=1, citation='王明（2021）', first_author='王明', year_label='2021')
        with self.assertRaisesRegex(ValueError, 'inside a printed author'):
            match('参见刘王明（2021）。', short, [solo, full_name])
        self.assertEqual(match('参见王明（2021）。', short, [solo, full_name])['attachments'], solo['pdfs'])

    def test_disambiguating_year_and_title_refer_to_their_own_fields(self):
        item = dict(key='SOLO', authors=['Vale'], date='2021', title='Research Notes',
                    doi='10.1234/one', pdfs=[{'key':'SYNTHETIC'}])
        anchor = 'Vale (2021b)'
        for ref, field in [('Vale, J. (2021a). A correction to the 2021b manual. https://doi.org/10.1234/one', 'doi'),
                           ('Vale, J. (2021b). Another study. Research Notes.', 'title'),
                           ('Vale, J. Correction to the 2021b manual. https://doi.org/10.1234/one', 'doi')]:
            request = dict(line=1, citation=anchor, first_author='Vale', year_label='2021b',
                           reference_line=ref, **{field:item[field]})
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'identifier/title'):
                match(anchor + '\n' + ref, request, [item])
        for ref in ('Vale, J. (2021b, June 8). Research Notes. Journal.',
                    'Vale, J. 2021b. Research Notes. Journal.',
                    'Vale, J. Research Notes. Journal, 2021b, 4.',
                    'Vale, J. “Research Notes.” Journal, 2021b, 4.',
                    'Vale. Research Notes[J]. Journal, 2021b, 4.'):
            request = dict(line=1, citation=anchor, first_author='Vale', year_label='2021b',
                           reference_line=ref, title=item['title'])
            with self.subTest(ref=ref):
                self.assertEqual(match(anchor + '\n' + ref, request, [item])['attachments'], item['pdfs'])

    def test_group_cannot_pair_one_author_with_another_year(self):
        text = "Synthetic comparison (Tavakoli, 2023; Other, 2025)."
        req = dict(line=1, citation="(Tavakoli, 2023; Other, 2025)", first_author="Tavakoli", year_label="2025")
        with self.assertRaisesRegex(ValueError, "single-work"):
            match(text, req, self.items)
        text = "合成引文（王明等，2023；陈林，2025）。"
        item = dict(self.items[0], authors=["王明", "赵丽"], date="2023")
        req.update(first_author="王明", year_label="2023", citation="王明等，2023")
        self.assertEqual(match(text, req, [item])["citation_match"], "matched")
        self.assertEqual(match(text, req, [dict(item, date="2025")])["citation_match"], "unverified")

class WordProtectionTests(unittest.TestCase):
    @staticmethod
    def synthetic_word(path, body, styles=None):
        with ZipFile(CASE / 'original.docx') as template, ZipFile(path, 'w') as output:
            for entry in template.infolist():
                data = template.read(entry)
                if entry.filename == MAIN:
                    data = f'<w:document xmlns:w="{W}"><w:body>{body}</w:body></w:document>'
                elif entry.filename == 'word/styles.xml' and styles is not None:
                    data = f'<w:styles xmlns:w="{W}">{styles}</w:styles>'
                output.writestr(entry, data)
        return dict(source_sha256=hashlib.sha256(path.read_bytes()).hexdigest())

    def test_hidden_runs_are_protected_and_explicitly_visible_runs_remain_editable(self):
        with tempfile.TemporaryDirectory() as tmp:
            for index, (hidden, shown) in enumerate([
                ('', 'false'), (' w:val="1"', '0'), (' w:val="true"', 'off'), (' w:val="on"', 'false'),
            ]):
                src, dest = Path(tmp) / f'source{index}.docx', Path(tmp) / f'edit{index}.docx'
                body = (f'<w:p><w:r><w:rPr><w:vanish{hidden}/></w:rPr><w:t>private marker</w:t></w:r>'
                        f'<w:r><w:rPr><w:vanish w:val="{shown}"/></w:rPr><w:t>marker</w:t></w:r></w:p>')
                plan = self.synthetic_word(src, body)
                with self.subTest(hidden=hidden, shown=shown):
                    with self.assertRaises(ManualEdit):
                        export(src, dict(plan, edits=[dict(paragraph=1, before='private', after='new')]), dest)
                    self.assertFalse(dest.exists())
                    export(src, dict(plan, edits=[dict(paragraph=1, before='marker', after='result')]), dest)
                    with ZipFile(dest) as z:
                        root = ET.fromstring(z.read(MAIN))
                    self.assertEqual(root.find(f'.//{TAG}p/{TAG}r/{TAG}t').text, 'private marker')
                    self.assertEqual(root.find(f'.//{TAG}del/{TAG}r/{TAG}delText').text, 'marker')
                    self.assertEqual(root.find(f'.//{TAG}ins/{TAG}r/{TAG}t').text, 'result')
                    self.assertEqual(root.find(f'.//{TAG}ins/{TAG}r/{TAG}rPr/{TAG}vanish').get(TAG + 'val'), shown)

    def test_style_inheritance_and_unrelated_targets(self):
        hidden = '<w:rPr><w:vanish/></w:rPr>'
        styles = (f'<w:style w:type="character" w:styleId="Hidden">{hidden}</w:style>'
                  '<w:style w:type="character" w:styleId="Derived"><w:basedOn w:val="Hidden"/></w:style>'
                  f'<w:style w:type="paragraph" w:styleId="HiddenPara">{hidden}</w:style>')
        derived = '<w:rStyle w:val="Derived"/>'
        pstyle = '<w:pPr><w:pStyle w:val="HiddenPara"/></w:pPr>'
        body = (f'<w:p><w:r><w:rPr>{derived}</w:rPr><w:t>marker</w:t></w:r><w:r><w:t>marker</w:t></w:r></w:p>'
                f'<w:p>{pstyle}<w:r><w:t>hidden</w:t></w:r></w:p>'
                f'<w:p>{pstyle}<w:r><w:rPr>{derived}</w:rPr><w:t>uncertain</w:t></w:r></w:p>'
                f'<w:p>{pstyle}<w:r><w:rPr>{derived}<w:vanish w:val="0"/></w:rPr><w:t>override</w:t></w:r></w:p>'
                '<w:p><w:r><w:t>ordinary</w:t></w:r></w:p>')
        with tempfile.TemporaryDirectory() as tmp:
            src, dest = Path(tmp) / 'source.docx', Path(tmp) / 'edit.docx'
            plan = self.synthetic_word(src, body, styles)
            for number, before in [(2, 'hidden'), (3, 'uncertain')]:
                with self.subTest(number=number), self.assertRaises(ManualEdit):
                    export(src, dict(plan, edits=[dict(paragraph=number, before=before, after='new')]), dest)
                self.assertFalse(dest.exists())
            edits = [dict(paragraph=n, before=s, after='new') for n, s in [(1,'marker'), (4,'override'), (5,'ordinary')]]
            export(src, dict(plan, edits=edits), dest)
            with ZipFile(dest) as z:
                root = ET.fromstring(z.read(MAIN))
            self.assertEqual([e.text for e in root.iter(TAG + 'delText')], ['marker', 'override', 'ordinary'])
            self.assertEqual(root.find(f'.//{TAG}p/{TAG}r/{TAG}t').text, 'marker')

    def test_document_or_default_style_hiding_respects_direct_override(self):
        body = ('<w:p><w:r><w:t>private</w:t></w:r>'
                '<w:r><w:rPr><w:vanish w:val="off"/></w:rPr><w:t>public</w:t></w:r></w:p>')
        vanish = '<w:rPr><w:vanish/></w:rPr>'
        with tempfile.TemporaryDirectory() as tmp:
            for i, styles in enumerate([f'<w:docDefaults><w:rPrDefault>{vanish}</w:rPrDefault></w:docDefaults>',
                                        f'<w:style w:type="paragraph" w:styleId="Main" w:default="1">{vanish}</w:style>']):
                src, dest = Path(tmp) / f'source{i}.docx', Path(tmp) / f'edit{i}.docx'
                plan = self.synthetic_word(src, body, styles)
                with self.subTest(styles=styles):
                    with self.assertRaises(ManualEdit):
                        export(src, dict(plan, edits=[dict(paragraph=1, before='private', after='new')]), dest)
                    self.assertFalse(dest.exists())
                    export(src, dict(plan, edits=[dict(paragraph=1, before='public', after='new')]), dest)
                    with ZipFile(dest) as z:
                        self.assertEqual(ET.fromstring(z.read(MAIN)).find(f'.//{TAG}delText').text, 'public')

    def test_font_glyph_and_nested_textbox_interrupt_outer_paragraph_anchors(self):
        glyph = '<w:sym w:font="Symbol" w:char="F0B1"/>'
        box = ('<w:pict xmlns:v="urn:schemas-microsoft-com:vml"><v:shape id="box"><v:textbox>'
               '<w:txbxContent><w:p><w:r><w:t>marker in box</w:t></w:r></w:p></w:txbxContent>'
               '</v:textbox></v:shape></w:pict>')
        with tempfile.TemporaryDirectory() as tmp:
            src, dest = Path(tmp) / 'source.docx', Path(tmp) / 'edit.docx'
            body = (f'<w:p><w:r><w:t>mark</w:t>{glyph}<w:t>er and </w:t></w:r>'
                    f'<w:r>{box}</w:r><w:r><w:t>marker</w:t></w:r></w:p>')
            plan = self.synthetic_word(src, body)
            for number, before in [(1, 'marker and'), (1, 'in box'), (2, 'in box')]:
                with self.subTest(number=number, before=before), self.assertRaises(ManualEdit):
                    export(src, dict(plan, edits=[dict(paragraph=number, before=before, after='else')]), dest)
                self.assertFalse(dest.exists())
            export(src, dict(plan, edits=[dict(paragraph=1, before='marker', after='result')]), dest)
            with ZipFile(src) as a, ZipFile(dest) as b:
                original, edited = [ET.fromstring(z.read(MAIN)) for z in (a, b)]
            self.assertEqual(edited.find(f'.//{TAG}delText').text, 'marker')
            for name in ('sym', 'pict'):
                self.assertEqual(ET.tostring(original.find('.//' + TAG + name)),
                                 ET.tostring(edited.find('.//' + TAG + name)))

    def test_text_after_spanning_field_and_word_separators(self):
        body = ('<w:p><w:r><w:fldChar w:fldCharType="begin"/></w:r></w:p>'
                '<w:p><w:r><w:t>cached</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>'
                '<w:r><w:t>mark</w:t></w:r><w:r><w:tab/></w:r><w:r><w:t>er</w:t></w:r>'
                '<w:r><w:t> and marker.</w:t></w:r></w:p>')
        with tempfile.TemporaryDirectory() as tmp:
            src, dest = Path(tmp) / "synthetic.docx", Path(tmp) / "review.docx"
            plan = self.synthetic_word(src, body)
            for old in ("cached", "ercached", "mark\ter"):
                with self.subTest(old=old), self.assertRaises(ValueError):
                    export(src, dict(plan, edits=[dict(paragraph=2, before=old, after="new")]), dest)
                self.assertFalse(dest.exists())
            export(src, dict(plan, edits=[dict(paragraph=2, before="marker", after="result")]), dest)
            with ZipFile(dest) as pkg:
                doc = ET.fromstring(pkg.read(MAIN))
            self.assertEqual([e.text for e in doc.iter(TAG + "delText")], ["marker"])
            self.assertEqual([e.text for e in doc.find(".//" + TAG + "ins").iter(TAG + "t")], ["result"])
            self.assertEqual(len(list(doc.iter(TAG + "tab"))), 1)
            self.assertEqual([e.get(TAG + "fldCharType") for e in doc.iter(TAG + "fldChar")], ["begin", "end"])

    def test_field_spanning_paragraphs_and_pending_header(self):
        plan = json.loads((CASE/'word-plan.json').read_text())
        def field(kind):
            return f'<w:r><w:fldChar w:fldCharType="{kind}"/></w:r>'
        with tempfile.TemporaryDirectory() as tmp:
            for mode in ('field', 'header', 'signature', 'unclosed'):
                src = Path(tmp)/(mode+'.docx')
                dest = Path(tmp)/(mode+'-out.docx')
                with ZipFile(CASE/'original.docx') as orig, ZipFile(src,'w') as out:
                    for name in orig.namelist():
                        b = orig.read(name)
                        if name == MAIN and mode in ('field','unclosed'):
                            d = minidom.parseString(b)
                            ps = d.getElementsByTagNameNS(W,'p')
                            for idx,kind in [(15,'begin'),(18,'end')] if mode=='field' else [(15,'begin')]:
                                node = minidom.parseString(f'<root xmlns:w="{W}">{field(kind)}</root>').documentElement.firstChild
                                ps[idx].appendChild(d.importNode(node,True))
                            b=d.toxml(encoding='utf-8')
                        out.writestr(name,b)
                    if mode=='header':
                        out.writestr('word/header1.xml',f'<w:hdr xmlns:w="{W}"><w:p><w:ins w:id="1"/></w:p></w:hdr>')
                    if mode=='signature':
                        out.writestr('_xmlsignatures/sig1.xml','<Signature/>')
                with self.subTest(mode=mode),self.assertRaises(ManualEdit):
                    export(src,plan|{'source_sha256':hashlib.sha256(src.read_bytes()).hexdigest()},dest)
                self.assertFalse(dest.exists())

    def test_multiple_proposals_one_paragraph_or_ambiguous_anchor(self):
        plan=json.loads((CASE/'word-plan.json').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            for edits in [[plan['edits'][0]]*2,[dict(paragraph=17,before='e',after='X')]]:
                with self.assertRaises(ManualEdit):
                    export(CASE/'original.docx',plan|{'edits':edits},Path(tmp)/'out.docx')

class CitationFieldTests(unittest.TestCase):
    def test_cached_citation_and_code_protected_adjacent_replacement_allowed(self):
        src = CASE/'citation-field.docx'
        plan = json.loads((CASE/'citation-field-plan.json').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/'out.docx'
            export(src,plan,out)
            for name in (TAG+'instrText', TAG+'fldChar'):
                with ZipFile(src) as a,ZipFile(out) as b:
                    self.assertEqual([ET.tostring(e) for e in ET.fromstring(a.read(MAIN)).iter(name)],
                                     [ET.tostring(e) for e in ET.fromstring(b.read(MAIN)).iter(name)])
            self.assertEqual(projected_paragraphs(out,'reject'),projected_paragraphs(src))
            for old in ['Tavakoli et al.', '(2023) found']:
                protected = dict(plan,edits=[dict(paragraph=18,before=old,after='altered')])
                with self.assertRaises(ManualEdit):
                    export(src,protected,Path(tmp)/'field.docx')

class ExactAnchorTests(unittest.TestCase):
    def test_word_nonbreaking_space_requires_source_anchor(self):
        plan = json.loads((CASE/'word-plan.json').read_text())
        edit = plan['edits'][1]
        mismatched = dict(plan, edits=[edit | {'before': edit['before'].replace('\u00a0',' ')}])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'word.docx'
            with self.assertRaises(ManualEdit):
                export(CASE/'original.docx', mismatched, path)
            self.assertFalse(path.exists())
            export(CASE/'original.docx', plan, path)
            self.assertEqual(projected_paragraphs(path),projected_paragraphs(CASE/'tracked.docx'))


class SelectionTests(unittest.TestCase):
    def test_chinese_split_and_literal_names_match_the_printed_full_author(self):
        from io import BytesIO
        from unittest.mock import patch
        from zotero_evidence import snapshot

        authors = {
            'SPLIT001': {'lastName': '王', 'firstName': '明'},
            'OTHER001': {'lastName': '王', 'firstName': '敏'},
            'LITRL001': {'name': '王明'},
            'LATIN001': {'lastName': 'Wang', 'firstName': 'Ming'},
            'GROUP001': {'name': '合成研究组'},
        }
        def read(url, timeout):
            key = url.rsplit('/', 1)[-1]
            body = {'data': {'key': key, 'itemType': 'journalArticle', 'title': 'Synthetic',
                            'DOI': '10.1234/synthetic', 'date': '2023',
                            'creators': [dict(authors[key], creatorType='author')]}} if key in authors else []
            return BytesIO(json.dumps(body).encode())

        with patch('zotero_evidence.build_opener') as client:
            client.return_value.open.side_effect = read
            items = snapshot(list(authors), 23119)
        self.assertEqual(items[0]['authors'], ['王'])
        for author, keys in [('王明', ['SPLIT001', 'LITRL001']), ('王敏', ['OTHER001']),
                             ('Wang', ['LATIN001']), ('合成研究组', ['GROUP001']), ('王', []), ('李明', [])]:
            with self.subTest(author=author):
                citation = f'{author}（2023）'
                result = match(citation, dict(line=1, citation=citation, first_author=author, year_label='2023'), items)
                self.assertEqual(result['candidate_keys'], keys)
                self.assertEqual(result['citation_match'], 'matched' if keys else 'unverified')
                self.assertEqual(result['duplicate_records'], len(keys) > 1)
                self.assertEqual(result['support_level'], 'unverified')
        citation = '王（2023）'
        reference = '王（2023）. Synthetic. https://doi.org/10.1234/synthetic'
        request = dict(line=1, citation=citation, first_author='王', year_label='2023',
                       reference_line=reference, doi='10.1234/synthetic')
        anchored = match(citation + '\n' + reference, request, items[:2])
        self.assertEqual(anchored['citation_match'], 'unverified')
        self.assertEqual(anchored['candidate_keys'], ['SPLIT001', 'OTHER001'])
        self.assertEqual(match(citation + '\n' + reference, request, items[:1])['citation_match'], 'matched')

    def test_only_selected_parents_paged_children_and_missing_file(self):
        from io import BytesIO
        from unittest.mock import patch
        from urllib.error import HTTPError
        from zotero_evidence import snapshot
        routes = []
        missing_response = BytesIO(b"Missing synthetic attachment")
        def read(url, timeout):
            suffix = url.split('/items/')[-1]
            routes.append(suffix)
            if suffix == 'SELECT01':
                obj = {'data':{'key':'SELECT01','itemType':'journalArticle','creators':[{'creatorType':'author','name':'Institution'}],'date':'2025','DOI':'10.1234/test','title':'Synthetic'}}
            elif suffix.endswith('start=0'):
                obj = [{'data':{'itemType':'note'}}]*100
            elif suffix.endswith('start=100'):
                obj = [{'data':{'parentItem':'SELECT01','contentType':'application/pdf','key':'MISSING1'}}]
            else:
                raise HTTPError(url,404,'Missing local file',{},missing_response)
            return BytesIO(json.dumps(obj).encode())
        with patch('zotero_evidence.build_opener') as client:
            client.return_value.open.side_effect=read
            rows=snapshot(['SELECT01','SELECT01'],24867)
            self.assertTrue(missing_response.closed)
            self.assertEqual(rows[0]['pdfs'][0]['file_url'],None)
            self.assertEqual(rows[0]['authors'],['Institution'])
            self.assertEqual(routes,['SELECT01','SELECT01/children?limit=100&start=0','SELECT01/children?limit=100&start=100','MISSING1/file/view/url'])
            with self.assertRaises(ValueError):
                snapshot(['invalid-key'],24867)
