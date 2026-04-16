import openpyxl
import json
import re
import unicodedata

wb = openpyxl.load_workbook('bip_edukacja.xlsx')
ws = wb['Wykaz - jednostki samorz\u0105dowe']

# Wyciągnij wszystkie szkoły z adresami (tylko siedziby)
adresy_excel = {}
for row in range(3, ws.max_row + 1):
    typ_lok = ws.cell(row=row, column=14).value or ''
    if typ_lok != 'siedziba':
        continue

    nazwa = (ws.cell(row=row, column=11).value or '').strip()
    if not nazwa:
        continue

    ulica = (ws.cell(row=row, column=21).value or '').strip()
    nr = str(ws.cell(row=row, column=22).value or '').strip()
    kod = (ws.cell(row=row, column=23).value or '').strip()

    adresy_excel[nazwa] = {
        'ulica': f'{ulica} {nr}'.strip(),
        'kod_pocztowy': kod,
    }

print(f'Szkół w Excelu (siedziby): {len(adresy_excel)}')


def normalize(s):
    '''Normalizuj nazwę — usuń akcenty, znaki specjalne, skróty'''
    s = s.lower().strip()
    # Zamień akcenty na zwykłe litery (é->e, í->i)
    s = unicodedata.normalize('NFD', s)
    s = ''.join(c for c in s if unicodedata.category(c) != 'Mn')
    # Usuń cudzysłowy i myślniki
    s = s.replace('\u201e', '').replace('\u201d', '').replace('"', '')
    s = s.replace('\u2013', '-').replace('\u2014', '-')
    # Rozwiń skróty
    s = s.replace('odd.', 'oddzialami')
    # Usuń kropki po skrótach (dr. -> dr, inż. -> inż)
    s = re.sub(r'\.', '', s)
    # Usuń wielokrotne spacje
    s = re.sub(r'\s+', ' ', s)
    return s


# Wczytaj dane
with open('dane_szkoly_2025.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

nasze_szkoly = sorted(set(r['nazwa_szkoly'] for r in data))

# Buduj mapę: nazwa_nasza -> adres
adres_map = {}

for szkola in nasze_szkoly:
    norm = normalize(szkola)

    # 1. Dokładne dopasowanie
    if szkola in adresy_excel:
        adres_map[szkola] = adresy_excel[szkola]
        continue

    # 2. Dopasowanie po normalizacji
    found = False
    for excel_nazwa, adres in adresy_excel.items():
        if normalize(excel_nazwa) == norm:
            adres_map[szkola] = adres
            found = True
            break
    if found:
        continue

    # 3. Zawieranie
    for excel_nazwa, adres in adresy_excel.items():
        en = normalize(excel_nazwa)
        if norm in en or en in norm:
            adres_map[szkola] = adres
            found = True
            break
    if found:
        continue

    # 4. Porównanie numerów + typ szkoły
    for excel_nazwa, adres in adresy_excel.items():
        nums_a = set(re.findall(r'\b\d+\b', norm))
        nums_b = set(re.findall(r'\b\d+\b', normalize(excel_nazwa)))
        if nums_a and nums_a == nums_b:
            typy = ['liceum', 'technikum', 'branzowa']
            typ_a = [t for t in typy if t in norm]
            typ_b = [t for t in typy if t in normalize(excel_nazwa)]
            if typ_a and typ_a == typ_b:
                adres_map[szkola] = adres
                found = True
                break

matched = len(adres_map)
unmatched = [s for s in nasze_szkoly if s not in adres_map]
print(f'Dopasowanych: {matched}/{len(nasze_szkoly)}')

if unmatched:
    print(f'Niedopasowanych: {len(unmatched)}')
    for u in unmatched:
        print(f'  BRAK: {u}')

# Dopisz adresy do danych
for row in data:
    nazwa = row['nazwa_szkoly']
    if nazwa in adres_map:
        row['ulica'] = adres_map[nazwa]['ulica']
        row['kod_pocztowy'] = adres_map[nazwa]['kod_pocztowy']
    else:
        row['ulica'] = ''
        row['kod_pocztowy'] = ''

# Zapisz
with open('dane_szkoly_2025.json', 'w', encoding='utf-8') as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

print(f'\nZaktualizowano dane_szkoly_2025.json — {matched} szkół z adresami')
