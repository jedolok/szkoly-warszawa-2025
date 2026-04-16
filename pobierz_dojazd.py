import json
import time
import urllib.request
import urllib.parse
import sys
from datetime import datetime, timezone, timedelta

sys.stdout.reconfigure(encoding='utf-8')

API_KEY = 'TWOJ_KLUCZ_GOOGLE_MAPS_API'
ORIGIN = 'PKP Płudy, Warszawa, Polska'

# Czas odjazdu: najbliższy poniedziałek o 7:30 czasu warszawskiego
# (Google wymaga przyszłej daty dla transit)
now = datetime.now(timezone.utc)
# Znajdź najbliższy poniedziałek
days_ahead = (7 - now.weekday()) % 7
if days_ahead == 0:
    days_ahead = 7
next_monday = now.replace(hour=5, minute=30, second=0, microsecond=0) + timedelta(days=days_ahead)
# 5:30 UTC = 7:30 CEST (Warszawa latem)
departure_ts = int(next_monday.timestamp())
print(f'Czas odjazdu: {next_monday.isoformat()} UTC (7:30 czasu warszawskiego)')

# Wczytaj dane
with open('dane_szkoly_2025.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

# Unikalne adresy
addr_map = {}
for r in data:
    key = (r['ulica'], r['kod_pocztowy'])
    if key not in addr_map:
        addr_map[key] = f'{r["ulica"]}, {r["kod_pocztowy"]} Warszawa'

addresses = list(addr_map.values())
addr_keys = list(addr_map.keys())
print(f'Unikalnych adresów: {len(addresses)}')


def query_distance_matrix(destinations, mode):
    '''Zapytaj Distance Matrix API o czasy dojazdu'''
    params = {
        'origins': ORIGIN,
        'destinations': '|'.join(destinations),
        'mode': mode,
        'language': 'pl',
        'key': API_KEY,
    }
    if mode == 'transit':
        params['departure_time'] = str(departure_ts)
        params['transit_mode'] = 'bus|subway|train|tram|rail'
    elif mode == 'driving':
        params['departure_time'] = str(departure_ts)

    url = 'https://maps.googleapis.com/maps/api/distancematrix/json?' + urllib.parse.urlencode(params)
    req = urllib.request.Request(url)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())


# Batchuj po 25 (limit API)
BATCH = 25
results = {}  # (ulica, kod) -> {transit_min, driving_min}

for mode in ['transit', 'driving']:
    print(f'\n=== Tryb: {mode} ===')
    for i in range(0, len(addresses), BATCH):
        batch_addrs = addresses[i:i + BATCH]
        batch_keys = addr_keys[i:i + BATCH]
        batch_num = i // BATCH + 1
        total_batches = (len(addresses) + BATCH - 1) // BATCH
        print(f'  Batch {batch_num}/{total_batches} ({len(batch_addrs)} adresów)...')

        try:
            resp = query_distance_matrix(batch_addrs, mode)
        except Exception as e:
            print(f'  BŁĄD: {e}')
            continue

        if resp.get('status') != 'OK':
            print(f'  BŁĄD API: {resp.get("status")} - {resp.get("error_message", "")}')
            continue

        elements = resp['rows'][0]['elements']
        for j, elem in enumerate(elements):
            key = addr_keys[i + j]
            if key not in results:
                results[key] = {}

            if elem['status'] == 'OK':
                duration_sec = elem['duration']['value']
                duration_min = round(duration_sec / 60)
                results[key][f'{mode}_min'] = duration_min
                # Dla driving z korkami
                if 'duration_in_traffic' in elem:
                    traffic_min = round(elem['duration_in_traffic']['value'] / 60)
                    results[key]['driving_traffic_min'] = traffic_min
            else:
                print(f'    Brak trasy do {batch_addrs[j]}: {elem["status"]}')
                results[key][f'{mode}_min'] = None

        # Pauza między batchami żeby nie przekroczyć limitu
        time.sleep(0.5)

# Dopisz do danych
for row in data:
    key = (row['ulica'], row['kod_pocztowy'])
    info = results.get(key, {})
    row['dojazd_transit_min'] = info.get('transit_min')
    row['dojazd_samochod_min'] = info.get('driving_min')
    if 'driving_traffic_min' in info:
        row['dojazd_samochod_korki_min'] = info['driving_traffic_min']

# Zapisz
with open('dane_szkoly_2025.json', 'w', encoding='utf-8') as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

# Statystyki
transit_ok = sum(1 for k, v in results.items() if v.get('transit_min') is not None)
driving_ok = sum(1 for k, v in results.items() if v.get('driving_min') is not None)
print(f'\n=== Podsumowanie ===')
print(f'Adresy z czasem transit: {transit_ok}/{len(addresses)}')
print(f'Adresy z czasem driving: {driving_ok}/{len(addresses)}')

if transit_ok > 0:
    times = [v['transit_min'] for v in results.values() if v.get('transit_min')]
    print(f'Transit: min={min(times)} min, max={max(times)} min, śr={sum(times)/len(times):.0f} min')
if driving_ok > 0:
    times = [v['driving_min'] for v in results.values() if v.get('driving_min')]
    print(f'Driving: min={min(times)} min, max={max(times)} min, śr={sum(times)/len(times):.0f} min')

print('\nZaktualizowano dane_szkoly_2025.json')
