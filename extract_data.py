import fitz
import json
import re
from collections import defaultdict

doc = fitz.open('Minimalna liczba punktów_zakwalifikowani_2025.pdf')

# Granice kolumn (x-pozycje w PDF)
COL_BOUNDS = [
    ('dzielnica', 0, 47),
    ('nazwa_szkoly', 47, 335),
    ('symbol', 335, 395),
    ('nazwa_oddzialu', 395, 610),
    ('punkty', 610, 900),
]

all_rows = []

for page_num in range(doc.page_count):
    page = doc[page_num]
    words = page.get_text('words')

    # Grupuj słowa po linii (y pozycja)
    lines = defaultdict(list)
    for w in words:
        y = round(w[1])
        lines[y].append(w)

    for y in sorted(lines.keys()):
        ws = sorted(lines[y], key=lambda w: w[0])

        cols = defaultdict(list)
        for w in ws:
            x = w[0]
            for col_name, x_min, x_max in COL_BOUNDS:
                if x_min <= x < x_max:
                    cols[col_name].append(w[4])
                    break

        if not cols.get('nazwa_oddzialu') and not cols.get('punkty'):
            continue
        dzielnica = ' '.join(cols.get('dzielnica', []))
        if dzielnica in ('Dzielnica', ''):
            continue

        nazwa_oddzialu = ' '.join(cols.get('nazwa_oddzialu', []))
        symbol = ' '.join(cols.get('symbol', []))
        punkty_raw = ' '.join(cols.get('punkty', []))

        # Wyciągnij symbol z nazwa_oddzialu jeśli brakuje
        if not symbol:
            # Symbol to pierwszy element przed [O], [D] itp.
            m = re.match(r'^(\S+)\s', nazwa_oddzialu)
            if m:
                symbol = m.group(1)

        # Parsuj typ oddziału: [O], [D], [DW], [I-i], [I-o], [M]
        typ = ''
        m = re.search(r'\[([^\]]+)\]', nazwa_oddzialu)
        if m:
            typ = m.group(1)

        # Parsuj profil (przedmioty) i języki
        # Format: "1A [O] geogr-hist-ang (ang*-hisz)"
        profil = ''
        jezyki = ''
        m = re.search(r'\]\s+(.+?)(?:\s+\((.+?)\))?$', nazwa_oddzialu)
        if m:
            profil = m.group(1).strip()
            jezyki = m.group(2) or ''

        # Parsuj punkty
        punkty = None
        if punkty_raw and punkty_raw != 'n.d.':
            try:
                punkty = float(punkty_raw)
            except ValueError:
                pass

        # Określ typ szkoły
        nazwa = ' '.join(cols.get('nazwa_szkoly', []))
        if 'Liceum' in nazwa:
            typ_szkoly = 'Liceum'
        elif 'Technikum' in nazwa:
            typ_szkoly = 'Technikum'
        elif 'Branżowa' in nazwa:
            typ_szkoly = 'Szkoła branżowa'
        else:
            typ_szkoly = 'Inne'

        row = {
            'dzielnica': dzielnica,
            'nazwa_szkoly': nazwa,
            'typ_szkoly': typ_szkoly,
            'symbol': symbol,
            'nazwa_oddzialu': nazwa_oddzialu,
            'typ_oddzialu': typ,
            'profil': profil,
            'jezyki': jezyki,
            'punkty': punkty,
            'punkty_tekst': punkty_raw if punkty_raw else 'n.d.',
        }
        all_rows.append(row)

doc.close()

# Zapisz jako JSON
with open('dane_szkoly_2025.json', 'w', encoding='utf-8') as f:
    json.dump(all_rows, f, ensure_ascii=False, indent=2)

print(f'Zapisano {len(all_rows)} wierszy do dane_szkoly_2025.json')

# Statystyki
dzielnice = set(r['dzielnica'] for r in all_rows)
szkoly = set(r['nazwa_szkoly'] for r in all_rows)
typy = set(r['typ_oddzialu'] for r in all_rows)
z_punktami = sum(1 for r in all_rows if r['punkty'] is not None)
bez_punktow = sum(1 for r in all_rows if r['punkty'] is None)

print(f'Dzielnic: {len(dzielnice)}')
print(f'Szkół: {len(szkoly)}')
print(f'Typy oddziałów: {typy}')
print(f'Z punktami: {z_punktami}, bez punktów (n.d.): {bez_punktow}')
