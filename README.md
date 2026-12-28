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
- `ro`/`relay`, `do`, `led` (User-LEDs) -> Schalter
- `di`/`input` -> Binärsensor
- `ai` -> Sensor (V/mA)
- `temp` (1-Wire) -> Temperatursensor
- `ao` -> Number, Einheit und Bereich je nach Modus (0-10 V, 0-20 mA). Im Modus Widerstand ist der Wert eine Messung und nicht setzbar.
- `modbus_slave` -> Diagnose "Kommunikation" je Sektion bzw. Erweiterung
- Controller -> Diagnose "Evok-Version" und "WebSocket"

Standardmäßig deaktiviert, bei Bedarf in der Entitätsliste des Geräts aktivieren:
- `di` -> Sensor "Zähler" und Button "Zähler zurücksetzen"
- `ai`, `ao` -> Auswahl "Modus" (z. B. Spannung/Strom). Vor dem Umschalten die Verdrahtung prüfen. Evok setzt den Ausgang beim Wechsel auf 0.
- `do` -> Number "PWM-Tastgrad" (0-100 %) und "PWM-Frequenz". Die Frequenz gilt für alle Ausgänge der Gruppe. Ein Tastgrad über 0 ersetzt den Schaltzustand, Schalten beendet die PWM.

Neue Circuits (z. B. Erweiterungsmodule) werden zur Laufzeit automatisch ergänzt.

## Geräte
- Controller: Hauptgerät mit Modell, Seriennummer und Evok-Version. 1-Wire-Temperatursensoren hängen direkt daran.
- Eingebaute Sektionen (z. B. `1_01`) sind Child Devices des Controllers.
- Erweiterungsmodule (z. B. `xS51_01`) sind eigene Geräte, die über den Controller verbunden sind. Alles am seriellen Bus (RTU) gilt als Erweiterung, auch mit rein numerischem Namen.

## Wechsel der IP-Adresse
Der Controller wird über Modell und Seriennummer erkannt (z. B. `m203-sn87`), nicht über die Adresse.
- Host als IP-Adresse: Ist der Controller dort nicht mehr erreichbar, sucht die Integration ihn per mDNS unter `<modell>-sn<seriennummer>.local` und übernimmt die neue Adresse. Das setzt eine frühere erfolgreiche Verbindung voraus.
- Host als Name (`M203-sn87.local` oder ein DNS-Name): Der Name wird bei jeder Verbindung neu aufgelöst.

mDNS funktioniert nur im selben Netzwerksegment. Liegen Home Assistant und Controller in verschiedenen Subnetzen/VLANs, den DNS-Namen des Controllers als Host eintragen oder am Router einen mDNS-Reflector aktivieren.
