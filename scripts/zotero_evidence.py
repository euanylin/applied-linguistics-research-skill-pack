#!/usr/bin/env python3
"""Read selected Zotero item keys on loopback and resolve located author-year citations."""
import argparse
import json
from pathlib import Path
import re
import unicodedata
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler

from run_workspace import physical_lines, write_json
from validate_corpus import canonical_doi


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def citation_name(creator):
    family = (creator.get('lastName') or '').strip()
    given = (creator.get('firstName') or '').strip()
    if family and given and all(unicodedata.name(c, '').startswith(('CJK UNIFIED IDEOGRAPH-', 'CJK COMPATIBILITY IDEOGRAPH-'))
                                or c in '〇·' for c in family + given):
        return family + given
    return family or creator.get('name')


def snapshot(keys, port):
    """Read only the selected parents and their PDF children; never follow a file URL."""
    client = build_opener(ProxyHandler({}), NoRedirect())
    base = f'http://127.0.0.1:{port}/api/users/0/items/'
    def read(route):
        with client.open(base + route, timeout=12) as response:
            return response.read().decode()
    result = []
    for key in dict.fromkeys(keys):
        if not re.fullmatch('[A-Z0-9]{8}', key):
            raise ValueError('Invalid Zotero item key')
        item = json.loads(read(key))['data']
        if item['key'] != key or item['itemType'] in ('attachment', 'note', 'annotation'):
            raise ValueError('Select bibliographic parent keys')
        authors = [a for a in item['creators'] if a['creatorType'] == 'author']
        creators = [a.get('lastName') or a.get('name') for a in authors]
        printed = [citation_name(a) for a in authors]
        pdfs = []
        start = 0
        while True:
            page = json.loads(read(f'{key}/children?limit=100&start={start}'))
            for child in page:
                data = child['data']
                if data.get('parentItem') != key or data.get('contentType') != 'application/pdf':
                    continue
                attachment = data['key']
                try:
                    location = read(attachment + '/file/view/url').strip()
                except HTTPError as error:
                    if error.code not in (400, 404):
                        raise
                    error.close()
                    location = None
                pdfs.append({'key': attachment, 'file_url': location, 'source_url': data.get('url')})
            if len(page) < 100:
                break
            start += len(page)
        result.append({'key': key, 'authors': creators, 'title': item.get('title'), 'date': item.get('date'),
                       'doi': canonical_doi(item.get('DOI')), 'pdfs': pdfs})
        if printed != creators:
            result[-1]['citation_names'] = printed
    return result


def matches_printed_coauthors(tail, additional_names):
    """Check any explicitly printed coauthors in order, allowing a final et al. or 等."""
    tail = tail.rstrip(' \t(（[［,，')
    abbreviated = re.search(r'(?:\bet\s+al\.?|等)$', tail, re.I)
    if abbreviated:
        tail = tail[:abbreviated.start()].rstrip(' \t,，')
    if not tail:
        return bool(additional_names) == bool(abbreviated)
    separator = r'\s*(?:[,，、]\s*(?:\band\b|&|和|与)?|\band\b|&|和|与)\s*'
    for name in additional_names:
        if not tail:
            return bool(abbreviated)
        if not name:
            return False
        printed = re.match(separator + re.escape(unicodedata.normalize('NFC', name)), tail, re.I)
        if not printed:
            return False
        tail = tail[printed.end():]
    return not tail and not abbreviated


def match(text, request, items):
    """One citation per request. Suffix mappings require an anchored bibliography entry."""
    anchor, author, year = (request[k] for k in ('citation', 'first_author', 'year_label'))
    if not author.strip() or not re.fullmatch(r'\d{4}[a-z]?', year):
        raise ValueError('A first author and printed year label are required')
    author = unicodedata.normalize('NFC', author)
    # A cited surname may precede initials or other authors. A hyphen or apostrophe can be part of the surname.
    name_end = (r'(?=\s*(?:$|[,，、.。&（(［\[]|and\b|et\s+al\b|[和与](?=[^\W\d_])'
                r'|等(?=[\s（(,，。]|$))|\s+(?-i:[A-Z]{1,3})\s*(?=[.,(（]))')
    author_name = re.compile(re.escape(author) + name_end, re.I)
    year_token = re.compile(r'(?<![0-9A-Za-z])' + year + r'(?![0-9A-Za-z])')
    lines = [line.rstrip('\r\n') for line in physical_lines(text)]
    line_num = request['line']
    if type(line_num) != int or not 1 <= line_num <= len(lines) or not anchor or lines[line_num-1].count(anchor) != 1:
        raise ValueError('Citation does not match its stated manuscript location/author/year')
    # An entire group can contain both tokens even when they belong to different works.
    author_segment = anchor.lstrip(" ([（［\t")
    line = lines[line_num - 1]
    start = line.index(anchor) + len(anchor) - len(author_segment)
    printed_year = year_token.search(author_segment)
    if not printed_year or not year_token.match(line, start + printed_year.start()):
        raise ValueError('Citation does not match its complete printed year label')
    if (start and unicodedata.name(author[0], '').startswith('LATIN ')
            and (unicodedata.name(line[start - 1], '').startswith('LATIN ')
                 or unicodedata.category(line[start - 1]).startswith('M')
                 or line[start - 1] in "-‐‑'’ʼ" and start > 1 and line[start - 2].isalpha())):
        raise ValueError('Citation begins inside a printed author name')
    if start and unicodedata.name(author[0], '').startswith('CJK '):
        through_author = unicodedata.normalize('NFC', line[:start] + author)
        for item in items:
            for name in item.get('citation_names', item['authors']):
                if name and len(name) > len(author) and name.endswith(author) and through_author.endswith(name):
                    raise ValueError('Citation begins inside a printed author name')
    prefix = line[:start].rstrip()
    previous_name = re.search(r"([^\W\d_]+)(?:\s+and|\s*([,，、和与]))$", prefix, re.I)
    if previous_name:
        within_group = max(map(prefix.rfind, "([（［")) > max(map(prefix.rfind, ")]）］"))
        word, separator = previous_name.groups()
        introduction = word.casefold() in {'see', 'compare', '例如', '比如', '如', '见', '参见', '详见', '另见', '亦见'}
        named = word[0].isupper() or unicodedata.name(word[0], '').startswith('CJK ')
        narrative_prose = (not within_group and separator in ('和', '与')
                           and re.fullmatch(r'(?:本|该|上述|这项|我们(?:的)?)(?:研究|实验|分析|结果|发现|结论)'
                                            r'(?:的?(?:结果|发现|结论))?', word))
        if named and not introduction and not narrative_prose and (within_group or separator in (None, '、', '和', '与')):
            raise ValueError('Select the citation starting with its first printed author')
    if prefix.endswith('&'):
        raise ValueError('Select the citation starting with its first printed author')
    printed_names = unicodedata.normalize('NFC', author_segment[:printed_year.start()])
    if (not author_name.match(printed_names)
            or re.search(r'[;；]', anchor)
            or len(re.findall(r'(?<![0-9A-Za-z])[12]\d{3}[a-z]?(?![0-9A-Za-z])', anchor)) != 1):
        raise ValueError('Select the exact single-work citation segment starting with its first author')
    doi = canonical_doi(request.get('doi'))
    title = ' '.join((request.get('title') or '').split())
    coauthors = printed_names[len(author):]
    candidates = []
    author_conflict = False
    for item in items:
        names = item.get('citation_names', item['authors'])
        if not names or not re.search(r'(?<!\d)' + year[:4] + r'(?!\d)', item['date'] or ''):
            continue
        if (unicodedata.normalize('NFC', names[0] or '').casefold() == author.casefold()
                or ((doi or title) and unicodedata.normalize('NFC', item['authors'][0] or '').casefold() == author.casefold())):
            if matches_printed_coauthors(coauthors, names[1:]):
                candidates.append(item)
            else:
                author_conflict = True
    printed_conflict_only = author_conflict and not candidates
    if doi or title:
        ref = request.get('reference_line', '')
        after_author = unicodedata.normalize('NFC', ref)[len(author):]
        reference_date = re.search(
            r'(?:[(（]\s*([12]\d{3}[a-z]?)(?:\s*[,，][^()（）.。]*)?\s*[)）]'
            r'|(?:^|[.,，。;；])\s*([12]\d{3}[a-z]?)(?=\s*(?:[.,，。:：;；]|$)))', after_author)
        doi_field = (r'(?:^|[\s\[(<（，；。])(?:https?://(?:dx\.)?doi\.org/|doi:\s*)?' + re.escape(doi)
                     + r'(?=$|[\s>\]]|[.,;。)）](?:\s|$))') if doi else None
        if title:
            # Bound the title by reference punctuation so a short title cannot select a longer work.
            ending = r'(?=\s*(?:$|[.?!](?=[\s》”"*]|$)|[。！？》”"*]|\[[A-Z]+\]))'
            if title[-1] in '.!?。！？':
                ending = r'(?=$|[\s》”"*])'
            title_text = r'\s+'.join(map(re.escape, unicodedata.normalize('NFC', title).split()))
            after_date = after_author[reference_date.end():] if reference_date else ''
            before_date = after_author[:reference_date.start()] if reference_date else ''
            title_matches = (re.match(r'^[\s.。,:，：“"《*]*' + title_text + ending, after_date, re.I)
                             or re.search(r'(?:^|[.。]\s*)[“"《*]?' + title_text
                                          + r'\s*\[[A-Z]+(?:/[A-Z]+)?\]', before_date, re.I)
                             or re.match(r'^[,，]?\s*(?:[A-Z]\.\s*)*[.。]?\s*[“"《*]?' + title_text
                                         + ending, before_date, re.I))
        if (ref not in lines or not author_name.match(unicodedata.normalize('NFC', ref))
                or not reference_date or year not in reference_date.groups()
                or (doi and not re.search(doi_field, ref, re.I))
                or (title and not title_matches)):
            raise ValueError('Disambiguation requires the printed first author, year, and identifier/title on one reference line')
        if doi:
            candidates = [i for i in candidates if i['doi'] == doi]
        if title:
            candidates = [i for i in candidates if ' '.join((i['title'] or '').split()).casefold() == title.casefold()]
    identities = {(i['doi'], (i['title'] or '').strip().casefold(), tuple(i.get('citation_names', i['authors']))) for i in candidates}
    resolved = len(candidates) == 1 or (len(identities) == 1 and all(i['doi'] for i in candidates))
    if len(year) == 5 and not (doi or title):
        resolved = False
    reason = 'matched selected records' if resolved else 'missing or ambiguous identity/suffix'
    if printed_conflict_only:
        reason = 'printed author list does not match the selected record(s)'
    return {'line': line_num, 'citation': anchor, 'citation_match': 'matched' if resolved else 'unverified',
            'reason': reason,
            'candidate_keys': [i['key'] for i in candidates], 'duplicate_records': resolved and len(candidates) > 1,
            'attachments': [p for i in candidates for p in i['pdfs']] if resolved else [],
            'source_identity': 'unverified', 'support_level': 'unverified'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest='command', required=True)
    get = subs.add_parser('select')
    get.add_argument('--port', type=int, default=23119)
    get.add_argument('--keys', nargs='+', required=True)
    audit = subs.add_parser('match')
    for arg in ('items', 'manuscript', 'requests'):
        audit.add_argument('--'+arg, required=True, type=Path)
    for sub in (get, audit):
        sub.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if args.command == 'select':
        rows = snapshot(args.keys, args.port)
    else:
        items = json.loads(args.items.read_text())
        manuscript = args.manuscript.read_text()
        rows = [match(manuscript, r, items) for r in json.loads(args.requests.read_text())]
    write_json(args.output, rows)


if __name__ == '__main__':
    main()
