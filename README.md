# Vu+ Manager

Home-Assistant-Custom-Integration für einen Vu+-Receiver. Das Projekt befindet
sich im Aufbau und ist noch nicht zur produktiven Verwendung bereit.

## Aktueller Stand

Die Einrichtung prüft die OpenWebif-Verbindung über die Timer- und
Aufnahmeliste. HTTP und HTTPS sowie optionale Basic-Authentifizierung werden
unterstützt. Bei HTTP werden Zugangsdaten unverschlüsselt übertragen; HTTPS
mit einem von Home Assistant als vertrauenswürdig akzeptierten Zertifikat wird
empfohlen. Die Daten bleiben im Home-Assistant-Config-Entry und werden nicht
über die Status-WebSocket-Schnittstelle ausgegeben.

Timer und Aufnahmen werden im Hintergrund alle fünf Minuten aktualisiert.
Der WebSocket-Befehl `vuplus_manager/status` meldet Verfügbarkeit, den
Zeitpunkt der letzten erfolgreichen Aktualisierung und den Capability-Status.
`vuplus_manager/epg/search` sucht mit `entry_id` und `query` bedarfsgerecht
im EPG. Jedes Ergebnis enthält Unix-Zeiten und einen Timerstatus: `active`,
`disabled`, `none` oder `unknown`. Bei veralteten oder unvollständigen
Timerdaten wird der Status als `unknown` angegeben.

Eine Dashboard-Karte, gespeicherte Filter, Bouquet-/Zeitansichten und
schreibende Aktionen sind noch nicht verfügbar. Nicht nachgewiesene
Receiver-Funktionen bleiben gesperrt. Die Kompatibilität mit dem Zielreceiver
und dem Testziel Home Assistant 2026.11.3 ist noch nicht geprüft.

## Entwicklung

Die bisherigen Tests wurden mit Python 3.13 und Home Assistant 2025.4.4
ausgeführt:

```bash
.venv/bin/python -m pytest -q
```

Benötigt werden `pytest`, `pytest-asyncio`, `pytest-aiohttp` und
`pytest-homeassistant-custom-component` in der Projektumgebung.