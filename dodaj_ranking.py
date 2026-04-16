import json
import re
import sys
import urllib.request

sys.stdout.reconfigure(encoding='utf-8')


def fetch_ranking(ranking_id, origin):
    url = f'https://api.perspektywy.pl/v1/rankings/{ranking_id}'
    req = urllib.request.Request(url, headers={
        'Accept': 'application/json',
        'Origin': origin,
    })
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read())


def extract_name(html):
    m = re.search(r'>([^<]+)<', html)
    return m.group(1).strip() if m else html.strip()


# Pobierz rankingi z API Perspektyw
print('Pobieram ranking liceów warszawskich...')
licea = fetch_ranking(
    '9xnj1fmz9xbb9m9nvngd1yeqwt9bc7gc',
    'https://2025.licea.perspektywy.pl'
)

print('Pobieram ranking techników warszawskich...')
technika = fetch_ranking(
    'merltf2pcy9fdqpohc8vbb8mbqe0jfd1',
    'https://2025.technika.perspektywy.pl'
)

# Buduj mapy rankingowe
# Licea: klucz = numer rzymski
licea_by_roman = {}
for r in licea['rank']:
    name = extract_name(r['name'])
    m = re.match(r'^([IVXLCDM]+)\s', name)
    if m:
        licea_by_roman[m.group(1)] = int(r['2025'])

print(f'Licea w rankingu: {len(licea["rank"])} (z numerem rzymskim: {len(licea_by_roman)})')

# Technika: klucz = znormalizowana nazwa
technika_rank = []
for r in technika['rank']:
    name = extract_name(r['name'])
    pos = int(r['2025'])
    technika_rank.append((name, pos))

print(f'Technika w rankingu: {len(technika_rank)}')

# Wczytaj dane
with open('dane_szkoly_2025.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

nasze_szkoly = sorted(set(r['nazwa_szkoly'] for r in data))

# Dopasuj
pozycje = {}  # nazwa_nasza -> (pozycja, typ_rankingu)

for szkola in nasze_szkoly:
    # 1. Licea — po numerze rzymskim
    if 'Liceum' in szkola:
        m = re.match(r'^([IVXLCDM]+)\s', szkola)
        if m and m.group(1) in licea_by_roman:
            pozycje[szkola] = (licea_by_roman[m.group(1)], 'licea')
            continue

    # 2. Technika — fuzzy match
    if 'Technikum' in szkola:
        best_match = None
        best_score = 0

        szkola_lower = szkola.lower()
        # Wyciągnij numer technikum
        m_num = re.search(r'nr\s+(\d+)', szkola_lower)
        szkola_num = m_num.group(1) if m_num else None

        # Wyciągnij kluczowe słowa (bez "technikum", "im.", "nr", "prof." itp.)
        stop = {'technikum', 'im', 'im.', 'nr', 'prof', 'prof.', 'dr', 'dr.', 'inż', 'inż.', 'z', 'i'}
        szkola_words = set(re.findall(r'[a-ząćęłńóśźż]+', szkola_lower)) - stop

        for rank_name, rank_pos in technika_rank:
            rank_lower = rank_name.lower()
            r_num = re.search(r'nr\s+(\d+)', rank_lower)
            rank_num = r_num.group(1) if r_num else None

            # Jeśli oba mają numer — muszą się zgadzać
            if szkola_num and rank_num:
                if szkola_num != rank_num:
                    continue
                # Numer się zgadza — sprawdź słowa kluczowe (dokładne lub prefixowe)
                rank_words = set(re.findall(r'[a-ząćęłńóśźż]+', rank_lower)) - stop
                common = szkola_words & rank_words
                # Sprawdź też prefixy (np. "elektr" pasuje do "elektroniczne")
                prefix_matches = 0
                for rw in rank_words:
                    for sw in szkola_words:
                        if sw.startswith(rw) or rw.startswith(sw):
                            if rw not in common and sw not in common:
                                prefix_matches += 1
                            break
                total_match = len(common) + prefix_matches
                # Wystarczy 1 dopasowanie LUB nasza nazwa nie ma extra słów
                # (wtedy numer wystarczy — np. "Technikum nr 7")
                szkola_extra = szkola_words - {'technikum'}
                if total_match >= 1 or len(szkola_extra) == 0:
                    score = 90 + total_match
                    if score > best_score:
                        best_score = score
                        best_match = rank_pos
                continue

            # Bez numerów — porównaj słowa kluczowe
            rank_words = set(re.findall(r'[a-ząćęłńóśźż]+', rank_lower)) - stop
            common = szkola_words & rank_words
            if len(common) >= 2:
                score = len(common) * 10
                if score > best_score:
                    best_score = score
                    best_match = rank_pos

            # Skróty — sprawdź czy słowa z rankingu są początkami słów z naszych
            if szkola_num is None and rank_num is None:
                rank_tokens = re.findall(r'[a-ząćęłńóśźż]+', rank_lower)
                match_count = 0
                for rt in rank_tokens:
                    if rt in stop:
                        continue
                    for sw in szkola_words:
                        if sw.startswith(rt) or rt.startswith(sw):
                            match_count += 1
                            break
                if match_count >= 2 and match_count > best_score:
                    best_score = match_count
                    best_match = rank_pos

        if best_match:
            pozycje[szkola] = (best_match, 'technika')

print(f'\nDopasowano: {len(pozycje)}/{len(nasze_szkoly)}')

# Pokaż wyniki
licea_count = sum(1 for _, (_, t) in pozycje.items() if t == 'licea')
tech_count = sum(1 for _, (_, t) in pozycje.items() if t == 'technika')
print(f'  Licea: {licea_count}, Technika: {tech_count}')

# Dopisz do danych
for row in data:
    nazwa = row['nazwa_szkoly']
    if nazwa in pozycje:
        pos, typ = pozycje[nazwa]
        row['ranking_perspektywy'] = pos
        row['ranking_perspektywy_typ'] = typ
    else:
        row['ranking_perspektywy'] = None
        row['ranking_perspektywy_typ'] = None

# Zapisz
with open('dane_szkoly_2025.json', 'w', encoding='utf-8') as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

# Statystyki
z_rank = sum(1 for r in data if r['ranking_perspektywy'] is not None)
bez_rank = sum(1 for r in data if r['ranking_perspektywy'] is None)
unique_z_rank = len(set(r['nazwa_szkoly'] for r in data if r['ranking_perspektywy'] is not None))
unique_bez_rank = len(set(r['nazwa_szkoly'] for r in data if r['ranking_perspektywy'] is None))
print(f'\nZapisano dane_szkoly_2025.json')
print(f'Szkoły z rankingiem: {unique_z_rank}, bez rankingu: {unique_bez_rank}')
print(f'(branżowe szkoły nie są objęte rankingiem Perspektyw)')
