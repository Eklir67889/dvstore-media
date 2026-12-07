# dvstore-media

Локальные копии рыночных фото D&V STORE (раньше — hotlink на li-phone.ru).

- `media/<категория>/<артикул>.jpg` — JPEG, ширина 800 px, quality 72.
- `media/map.json` — ключ позиции (`brand|model|memory|color`) -> относительный путь.

Workflow: `.github/workflows/import-media.yml` (Actions -> Import market photos).
