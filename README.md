# Unipi Neuron (Evok) für Home Assistant

Custom Integration für Unipi Neuron/Patron/Axon über die Evok-3.x-API. Einrichtung komplett per UI.

## Installation
Benötigt Home Assistant 2026.9 oder neuer.

1. Ordner `custom_components/unipi_evok` nach `/config/custom_components/` kopieren (oder als HACS-Custom-Repository einbinden).
2. Home Assistant neu starten.
3. Einstellungen > Geräte & Dienste > Integration hinzufügen > "Unipi Neuron (Evok)".

## Evok vorbereiten
- Evok 3.1 lauscht standardmäßig nur auf 127.0.0.1. In der Evok-Konfiguration eine erreichbare Adresse setzen.
- Optional `token` (Vollzugriff) oder `read_token` (nur lesen) setzen; der Token wird in der UI eingetragen.
- Für Push-Updates den WebSocket in der Evok-Konfiguration mit `enabled: true` aktivieren. Ohne WebSocket gilt das Polling-Intervall (Optionen).

## Entitäten
- `ro`/`relay`, `do` -> Schalter
- `di`/`input` -> Binärsensor
- `ai` -> Sensor (V/mA)
- `temp` (1-Wire) -> Temperatursensor
- `ao` -> Number (0-10 V)
- `modbus_slave` -> Diagnose "Kommunikation" je Sektion bzw. Erweiterung
- Controller -> Diagnose "Evok-Version" und "WebSocket"

Neue Circuits (z. B. Erweiterungsmodule) werden zur Laufzeit automatisch ergänzt.

## Geräte
- Controller: Hauptgerät mit Modell, Seriennummer und Evok-Version. 1-Wire-Temperatursensoren hängen direkt daran.
- Eingebaute Sektionen (z. B. `1_01`) sind Child Devices des Controllers.
- Erweiterungsmodule (z. B. `xS51_01`) sind eigene Geräte, die über den Controller verbunden sind. Alles am seriellen Bus (RTU) gilt als Erweiterung, auch mit rein numerischem Namen.
