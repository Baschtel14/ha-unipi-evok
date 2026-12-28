# Unipi Neuron (Evok) für Home Assistant

Custom Integration für Unipi Neuron/Patron/Axon über die Evok-3.x-API. Einrichtung komplett per UI.

> [!NOTE]
> This is an unofficial community project and is not affiliated with or endorsed by Unipi.
> This Project is mainly developed by AI. Use at your own risk.

## Installation
Benötigt Home Assistant 2026.9 oder neuer.

1. Ordner `custom_components/unipi_evok` nach `/config/custom_components/` kopieren (oder als HACS-Custom-Repository einbinden).
2. Home Assistant neu starten.
3. Einstellungen > Geräte & Dienste > Integration hinzufügen > "Unipi Neuron (Evok)".

Controller mit dem Standard-Hostnamen (z. B. `M203-sn87`) und Evok auf Port 8080 werden über DHCP auch automatisch gefunden und unter "Entdeckt" angeboten.

## Evok vorbereiten
- Evok 3.1 lauscht standardmäßig nur auf 127.0.0.1. In der Evok-Konfiguration eine erreichbare Adresse setzen.
- Optional `token` (Vollzugriff) oder `read_token` (nur lesen) setzen; der Token wird in der UI eingetragen.
- Für Push-Updates den WebSocket in der Evok-Konfiguration mit `enabled: true` aktivieren. Ohne WebSocket gilt das Polling-Intervall (Optionen).

## Entitäten
- `ro`/`relay`, `do` -> Schalter
- `led` (User-LEDs) -> Lampe (nur an/aus)
- `di`/`input` -> Binärsensor
- `temp` (1-Wire) -> Temperatursensor
- `modbus_slave` -> Diagnose "Kommunikation" je Sektion bzw. Erweiterung
- Controller -> Diagnose "Evok-Version" und "WebSocket"

Standardmäßig deaktiviert, bei Bedarf in der Entitätsliste des Geräts aktivieren:
- `ai` -> Sensor (V/mA)
- `ao` -> Number, Einheit und Bereich je nach Modus (0-10 V, 0-20 mA). Im Modus Widerstand ist der Wert eine Messung und nicht setzbar.
- `di` -> Sensor "Zähler" und Button "Zähler zurücksetzen"
- `ai`, `ao` -> Auswahl "Modus" (z. B. Spannung/Strom). Vor dem Umschalten die Verdrahtung prüfen. Evok setzt den Ausgang beim Wechsel auf 0.
- `do` -> Number "PWM-Tastgrad" (0-100 %) und "PWM-Frequenz". Die Frequenz gilt für alle Ausgänge der Gruppe; bei hohen Frequenzen ist die Schrittweite größer, weil die Hardware nicht jeden Wert erzeugen kann. Ein Tastgrad über 0 ersetzt den Schaltzustand, Schalten beendet die PWM.

Neue Circuits (z. B. Erweiterungsmodule) werden zur Laufzeit automatisch ergänzt.

## Entitäts-IDs
Der Controller heißt nach Modell und Seriennummer, z. B. "Unipi M203 SN87". Neue Entitäts-IDs beginnen damit (`switch.unipi_m203_sn87_...`) und hängen nicht von der IP-Adresse ab. Vor 1.3.0 angelegte Entitäten behalten ihre ID, damit Automationen und Dashboards weiter funktionieren.

## Umstieg auf 1.3.0
- Die User-LEDs sind Lampen (`light.`) statt Schalter (`switch.`). Die alten Schalter werden entfernt; Automationen und Dashboards anpassen.
- `ai` und `ao` sind nur bei neu angelegten Entitäten deaktiviert, vorhandene bleiben aktiv.

## Geräte
- Controller: Hauptgerät mit Modell, Seriennummer und Evok-Version. 1-Wire-Temperatursensoren hängen direkt daran.
- Eingebaute Sektionen (z. B. `1_01`) sind Child Devices des Controllers.
- Erweiterungsmodule (z. B. `xS51_01`) sind eigene Geräte, die über den Controller verbunden sind. Alles am seriellen Bus (RTU) gilt als Erweiterung, auch mit rein numerischem Namen.

## Wechsel der IP-Adresse
Der Controller wird über Modell und Seriennummer erkannt (z. B. `m203-sn87`), nicht über die Adresse.
- Host als IP-Adresse: Ist der Controller dort nicht mehr erreichbar, sucht die Integration ihn zuerst per mDNS unter `<modell>-sn<seriennummer>.local` und danach in den DHCP-Daten von Home Assistant unter dem Hostnamen `<modell>-sn<seriennummer>`. Die neue Adresse wird nur übernommen, wenn dort der Controller mit derselben Seriennummer antwortet. Das setzt eine frühere erfolgreiche Verbindung voraus.
- Host als Name (DNS-Name oder `M203-sn87.local`): Der Name wird bei jeder Verbindung neu aufgelöst und nicht ersetzt. `.local` funktioniert nur, wenn das Image des Controllers mDNS unterstützt.

mDNS funktioniert nur im selben Netzwerksegment. Aus anderen Subnetzen/VLANs kennt Home Assistant die DHCP-Daten nur, wenn eine Router-Integration (Geräte-Tracker mit IP, MAC und Hostname) sie liefert. Der Hostname des Controllers darf dafür nicht geändert sein. Was Home Assistant kennt, zeigt Einstellungen > System > Netzwerk > DHCP-Browser.

## License

[MIT](LICENSE) © 2026 Baschtel14