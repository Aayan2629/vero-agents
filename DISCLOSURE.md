# Disclosure

The hackathon rules ask teams to say what existed before the event and what was built during it.

## Before the hackathon (VERO, a Chrome extension)

VERO came 3rd at the Microburbs Hackathon. Before 11 December 2026 it already had:

- The Chrome extension: listing checks, Ask Vero and Saved tabs.
- The agreed-rents table (`data/agreed-rents.json`), built from NSW Fair Trading bond lodgements, Nov 2025 to Oct 2026.
- Bundled Overture Maps places (`data/places-sydney.json`) and Waverley Council DA data (`data/da-waverley.json`).
- Evidence rules: every claim shows its evidence, fewer than 5 similar ads means no verdict, 5 to 7 is "a bit high" at most, "high" needs 8+ ads and more than 8% above, agreed rents never change the verdict, and crime and trees are info only.

## Built during the hackathon (11 to 15 December 2026)

- This repo: the rent, claims and reviewer agents, the single-agent baseline, the handoff log, the reviewer's new rules (R1, R6 to R9, R11), the `vero` terminal app, the evaluation, the web demo page and the extension hook.
- The test set of 40 listings and its labels.

## Data, models and other people's work

| What | Source | Licence or terms |
| --- | --- | --- |
| Similar ads | Microburbs API, hackathon key (City of Sydney only), snapshot to 30 Oct 2026 | Microburbs hackathon terms; ads are saved with each listing, the key is not shared |
| Agreed rents | NSW Fair Trading rental bond lodgements | CC BY |
| Places | Overture Maps, release 2026-10-21 (supermarkets, gyms, venues) | CDLA Permissive 2.0, includes OpenStreetMap (ODbL) |
| Stations | OpenStreetMap railway stations and light rail stops, fetched 12 Dec 2026 (new in the hackathon) | ODbL |
| Named places | OpenStreetMap Nominatim search, bounded to about 3 km around each home (new in the hackathon) | ODbL, 1 request a second |
| Development applications | NSW Planning Portal Online DA data, City of Sydney and Waverley (`scripts/fetch_das.py`) | Open data |
| Late night trading areas, street trees | City of Sydney open data (Sydney DCP 2012 late night trading map, street tree inventory) | City of Sydney open data |
| Council boundaries | NSW Spatial Services administrative boundaries | CC BY |
| Listings | 40 current Domain rental ads, 12 Dec 2026. Original text kept off GitHub; public copies are rewritten | Used for evaluation only |
| Walking routes | OSRM on OpenStreetMap (routing.openstreetmap.de) | ODbL data, public demo server |
| Geocoding | OpenStreetMap Nominatim | ODbL, 1 request a second |
| Model | To be confirmed (default `claude-sonnet-5-5`) | |

Listing text in the public repo is rewritten in our own words from real Sydney listings. The originals stay off GitHub.
