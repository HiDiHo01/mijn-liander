# Mijn Liander

[English](README.md) | **Nederlands**

Home Assistant-integratie voor Mijn Liander.

## Vereisten

De huidige integratie vereist **Home Assistant Core 2026.12.2 of nieuwer**.
Dit is de minimaal ondersteunde en geteste release, inclusief de
[oplossing voor het kritieke JSON-beveiligingsprobleem](https://alerts.home-assistant.io/alerts/orjson/).
De integratie gebruikt Python 3.14-syntaxis; Core beheert zijn eigen Python-runtime.
Werk Home Assistant bij voordat je deze integratie installeert of bijwerkt.

## Installatie via Home Assistant Marketplace

Installeer Mijn Liander via de ingebouwde Marketplace. Open de repository in je
Home Assistant-instantie met onderstaande knop:

[![Open je Home Assistant-instantie en toon de Mijn Liander-repository in de Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=HiDiHo01&repository=mijn-liander&category=integration)

Je kunt de integratie ook rechtstreeks vanuit Home Assistant installeren:

1. Ga naar **Instellingen > Marketplace** en accepteer zo nodig de waarschuwing over community-inhoud.
2. Zoek naar **Mijn Liander**. Staat de integratie niet in de lijst, kies dan
   **Toevoegen via link** (Add from link), verbind zo nodig je GitHub-account
   en voer `https://github.com/HiDiHo01/mijn-liander` in. Kies **Toevoegen**
   en selecteer indien gevraagd **Integratie** als type.
3. Open de repository, kies **Installeren**, controleer de versie en bevestig.
4. Herstart Home Assistant als daarom wordt gevraagd.
5. Als de configuratie niet automatisch opent, ga dan naar
   **Instellingen > Apparaten & diensten > Integratie toevoegen**, selecteer
   **Mijn Liander** en log in met je Mijn Liander-account.

Updates verschijnen onder **Instellingen > Updates**. Herstart Home Assistant na
een update van de integratie.

### Migreren vanaf HACS

Sinds Home Assistant 2026.11 vervangt Marketplace de afzonderlijke
HACS-integratie. Bestaande HACS-installaties, aangepaste repositories en
update-entiteiten migreren automatisch wanneer Home Assistant na de upgrade start.
Installeer HACS niet opnieuw en voeg Mijn Liander niet nogmaals toe als de
integratie al geïnstalleerd en geconfigureerd is. Zie de
[officiële Marketplace-documentatie](https://www.home-assistant.io/integrations/marketplace/#coming-from-hacs).

Gasentiteiten worden alleen aangemaakt bij een actief gascontract. De integratie
verwijdert deze wanneer voor elk adres een lege gaslijst of uitsluitend inactieve
contracten worden bevestigd. Bij ontbrekende of ongeldige gasgegevens blijven
bestaande registraties behouden. Geldige elektriciteitsgegevens blijven beschikbaar.
Home Assistant probeert opnieuw gegevens op te halen als het antwoord geen bruikbare
aansluitingslijsten bevat.

Het gebruikersapparaat (User) bevat de gecombineerde sensor Adres en afzonderlijke
sensoren voor Postcode, Straat, Huisnummer, Toevoeging en Plaats. Ze gebruiken
hetzelfde accountadres en worden bijgewerkt met de coördinatorgegevens.
Ontbrekende of ongeldige velden zijn onbekend; een expliciet lege
huisnummertoevoeging blijft leeg. Huisnummers zijn tekst, zodat voorloopnullen
behouden blijven.

Je kunt meerdere Mijn Liander-accounts toevoegen door de integratie voor ieder
e-mailadres opnieuw toe te voegen. Elk account heeft eigen gegevens en apparaten.
Hetzelfde e-mailadres kan slechts eenmaal worden geconfigureerd; hoofdletters
en witruimte aan het begin of einde creëren geen afzonderlijk account.
Opnieuw inloggen vernieuwt de inloggegevens van het bestaande account; voeg een
nieuwe integratievermelding toe om een ander e-mailadres te gebruiken.
Nieuwe accounts krijgen genummerde titels zoals `Mijn Liander 1`. Tijdens de
configuratie vervangt de integratie oude titels die overeenkomen met het
inlog-e-mailadres, voordat netwerkverzoeken worden uitgevoerd. Aangepaste namen
en entiteits-ID's blijven behouden. Bij opnieuw inloggen worden alleen het
e-mailadres en de time-out voorgesteld. Voer het wachtwoord opnieuw in.

Bij iedere coördinatorverversing wordt één nieuw bearer-token verkregen voor
het ophalen van accountgegevens. Liander valideert het token. De integratie
decodeert de inhoud ervan niet meer en slaat het niet op in de
configuratievermelding. Tijdens de configuratie wordt een eventueel eerder
opgeslagen bearer-token verwijderd. Als de API de authenticatie afwijst
(HTTP 401 of 403), vraagt Home Assistant om opnieuw in te loggen.
Bij tijdelijke verbindingsproblemen en servicefouten probeert Home Assistant
het opnieuw in plaats van de configuratie definitief te laten mislukken.

Gebruik je Mijn Liander-inloggegevens in de inlogvelden. De integratie verzoekt
om automatisch aanvullen uit te schakelen, maar browsers en wachtwoordmanagers
kunnen dit verzoek negeren. Controleer vóór het verzenden of de voorgestelde
inloggegevens bij Mijn Liander horen.

De sensoren Opwekinstallaties en Opslaginstallaties gebruiken omlijnde
pictogrammen wanneer het aantal nul is en gevulde pictogrammen bij positieve
aantallen. Bij onbekende aantallen blijft het standaardpictogram behouden.
Dit visuele onderscheid geldt voor deze twee installatiesensoren.

Maximaal Vermogen en Netwerkkosten accepteren decimale komma's uit Mijn Liander,
zoals `8,1`, en leveren numerieke waarden aan Home Assistant. Ontbrekende
of ongeldige metingen worden als onbekend weergegeven. Netwerkkosten worden
standaard met twee decimalen weergegeven voor valutaopmaak. Maximaal Vermogen
wordt standaard met één decimaal weergegeven als de oorspronkelijke API-waarde
een komma bevat, anders met nul decimalen. Deze standaardweergave volgt
gegevensupdates en respecteert een door de gebruiker ingestelde
weergaveprecisie; de onderliggende meetwaarde wordt niet afgerond.

Maximale gascapaciteit is een geheeltallige sensor in kubieke meters per uur
(`m³/h`), weergegeven met nul decimalen. De sensor accepteert decimale komma's
en kapt het fractionele gedeelte richting nul af (`8,9` wordt `8`).
Ontbrekende of ongeldige waarden blijven onbekend.

Aanvullende sensoren tonen typen elektriciteits- en gasmeters, aantallen
contractloze zaken en het totale geregistreerde opwekvermogen en
zonnepanelenvermogen in kW. Voor de vermogenssommen moet elke installatie een
eindige, niet-negatieve waarde en een bekende kW-eenheid hebben; bij onvolledige
gegevens is de som onbekend in plaats van een gedeeltelijk totaal. Expliciet
lege installatielijsten leveren nul op; ontbrekende of ongeldige lijsten
zijn onbekend. Het aantal opwekinstallaties bevat in het attribuut
`installations` ook de toegestane registratie-, omvormer-, bron-,
identificatie- en vermogensvelden. De sensor Startdatum teruglevering bevat
een tijdstempel met tijdzone-informatie.

Binaire sensoren worden geïnitialiseerd met het eerste API-antwoord en
bijgewerkt via één coördinatorlistener. Expliciet `false` blijft uit;
ontbrekende of ongeldige vlaggen zijn onbekend. De verouderde binaire
sensor voor analoge meters is verwijderd, inclusief bestaande
registervermeldingen. Attributen van binaire sensoren en debuglogboeken
dupliceren geen ruwe accountgegevens of inloggegevens meer.

Registermigratie gebruikt de openbare Home Assistant-API voor het opzoeken
van entiteits-ID's. Als voor hetzelfde account zowel een oude als een
actuele unieke ID bestaat, behoudt de actuele vermelding haar entiteits-ID,
instellingen en apparaattoewijzing; de overbodige oude vermelding wordt
verwijderd. Bij het opruimen van inactieve gasentiteiten worden de eigen
unieke gas-ID's herkend, ook wanneer het apparaat ontbreekt of afwijkt van
het gasapparaat. Vermeldingen van andere configuratievermeldingen en
apparaten met resterende entiteiten blijven behouden.

## Handmatige installatie

1. Download de nieuwste compatibele stabiele versie via [Releases](https://github.com/HiDiHo01/mijn-liander/releases).
2. Kopieer de map `custom_components/mijn_liander` naar `<config>/custom_components/mijn_liander` in Home Assistant.
3. Herstart Home Assistant.
4. Voeg **Mijn Liander** toe via **Instellingen > Apparaten & diensten > Integratie toevoegen** en log in met je Mijn Liander-account.

## Ontwikkelcontroles

CI valideert HACS-metadata, Home Assistant-integratiemetadata en vertalingen
(hassfest), Python-linting en regressietests. HACS vereist dat de repository
het onderwerp `home-assistant` heeft.

Installeer met Python 3.14.2 of nieuwer de vastgelegde testafhankelijkheden
en voer de tests uit:

```shell
bash .github/scripts/install-test-dependencies.sh
python -m pytest -q
```

Het gedeelde installatiescript gebruikt standaard uitsluitend binaire
distributies en staat expliciet hash-geverifieerde brondistributies van
PyRIC toe. De workflows voor afhankelijkheidsupdates gebruiken hetzelfde
installatiescript na het genereren van het lockbestand. Een onverwachte
afhankelijkheid die uitsluitend als brondistributie beschikbaar is, zorgt
daardoor voor een validatiefout voordat een pull request wordt aangemaakt.
Installeer voor de lintcontrole Ruff 0.16.10 met
`python -m pip install ruff==0.16.10` en voer
`ruff check --config ruff.toml custom_components/mijn_liander tests .github/scripts/liander_live_test.py .github/scripts/release.py` uit.
Bewerk voor het bijwerken van het lockbestand `requirements_test.in` en
gebruik dezelfde compilerversies als beide workflows voor
afhankelijkheidsupdates (Python 3.14, pip 25.3 en pip-tools 7.6.2):

```shell
python -m pip install --only-binary=:all: "pip==25.3" "pip-tools==7.6.2"
pip-compile --generate-hashes --output-file=requirements_test.txt requirements_test.in
bash .github/scripts/install-test-dependencies.sh
```

Controleer de reproduceerbaarheid van een ongewijzigd lockbestand met
hetzelfde compileercommando zonder `--upgrade` en controleer
`git diff --exit-code -- requirements_test.txt`.
Gebruik `--upgrade` alleen bij het bewust vernieuwen van de vastgelegde
afhankelijkheidsversies.

## Gecontroleerde releases

Gebruik de workflows **Prepare release** en **Publish release** in plaats van
rechtstreeks een release aan te maken in de GitHub-interface. Beide worden
uitsluitend uitgevoerd vanaf de actuele `main` en delen een concurrencygroep.
Ze mergen nooit een PR en wijzigen of verwijderen nooit geforceerd een tag.

Eenmalige repositoryconfiguratie (door de beheerder):

1. Maak een afzonderlijke GitHub App aan die uitsluitend in deze repository
   is geïnstalleerd. Geef lees- en schrijfrechten voor Contents, Pull requests
   en Issues, en leesrechten voor Actions, Checks en Environments.
   Elke workflow vraagt een installatietoken met beperktere rechten aan.
2. Maak de omgevingen `release-prepare` en `release` aan, met een aangepast
   deploymentbeleid dat uitsluitend de branch `main` toestaat (geen tagbeleid).
   Stel voor `release` verplichte reviewers in, schakel het omzeilen door
   beheerders uit en voorkom zelfgoedkeuring als een afzonderlijke reviewer
   beschikbaar is.
3. Configureer in beide omgevingen de variabele `RELEASE_APP_CLIENT_ID`
   en het secret `RELEASE_APP_PRIVATE_KEY`. Gebruik voor deze sleutel nooit
   repositorybrede secrets. Bescherm `main` met verplichte PR-reviews en CI.
   Configureer waar mogelijk tagregels die wijzigingen, verwijderingen en
   ongeautoriseerde creatie voorkomen.
4. Verifieer de configuratie met een echte, geautoriseerde release voordat
   je deze elders hergebruikt.

Start Prepare release met een open trackingissue. Laat de versie leeg om
de UTC-kalenderdatum te gebruiken, of geef een ongebruikte, strikt nieuwere
`YYYY.MM.DD` op. De workflow maakt een PR met uitsluitend versiewijzigingen
aan op `release/<version>` en vraagt een CodeRabbit-review aan. Beoordeel
en merge de PR expliciet nadat CI is geslaagd. Merge tussen deze PR en
publicatie geen andere wijzigingen: de mergecommit moet de actuele
`main` blijven.

Start Publish release op main met de exacte versie, het gemergede
PR-nummer en het bijbehorende issue. Keur de beveiligde releasejob goed.
Deze controleert overeenkomende metadata, het lockbestand voor de nieuwste
stabiele Home Assistant-versie, CI en Validate voor de exacte main-commit,
een daadwerkelijke CodeRabbit-review van de release-PR-head en onopgeloste
reviewthreads. De GitHub App maakt de nieuwe tag atomair aan, wacht op
geslaagde tag-CI, controleert de voorwaarden opnieuw en maakt daarna de
stabiele release met gegenereerde releaseopmerkingen aan.
Bij mislukte tagcontroles wordt geen release gepubliceerd. Een tag kan
blijven bestaan als CI of een latere controle mislukt; onderzoek dit en
gebruik een nieuwe versie, overschrijf de tag nooit.
CI controleert bij iedere uitvoering ook of de metadata overeenkomen en
of deze gelijk zijn aan een eventuele tag met het voorvoegsel v.
Een rechtstreekse handmatige GitHub-release wordt niet uitsluitend door CI
tegengehouden; beperk het aanmaken van releases en tags met repositoryregels
en volg deze procedure.

De workflow legt geverifieerde release- en CI-links vast in het trackingissue.
Selecteer de optionele invoer voor het sluiten van het issue pas nadat alle
handmatige acceptatiecriteria onafhankelijk zijn bevestigd; de workflow vereist
bovendien minstens één afgevinkte taak en geen onafgevinkte taken.
Anders blijft het issue open. Marketplace-installatie en live
accountvalidatie zijn afzonderlijke controles en worden niet afgeleid uit
geslaagde release-CI. Sluit geen trackingoverzicht.

Offline regressietests voor releases:

```shell
python -m pytest -q tests/test_release.py
python .github/scripts/release.py check
ruff check --config ruff.toml .github/scripts/release.py tests/test_release.py
```

## Optionele live API-smoketests

Configureer de beveiligde omgeving `liander-live-test` met een deploymentregel
die uitsluitend `main` toestaat en waar beschikbaar verplichte goedkeuring.
Configureer onderstaande omgevingssecrets (plaats inloggegevens nooit in de
repository of in workflowinvoer):

| Workflow | Omgevingssecrets | Verwachte actieve contracten |
| --- | --- | --- |
| Liander live API test | `LIANDER_USERNAME`, `LIANDER_PASSWORD` | Alleen elektriciteit |
| Liander live API test gas | `LIANDER_USERNAME_A`, `LIANDER_PASSWORD_A` | Elektriciteit en gas |

Start elke workflow onafhankelijk en uitsluitend op `main`. Beide koppelen hun
eigen secretpaar aan dezelfde runtimevariabelen voor inloggegevens en gebruiken
het gedeelde script `.github/scripts/liander_live_test.py`. De workflows stellen
`LIANDER_EXPECT_GAS` expliciet in op respectievelijk `"false"` of `"true"`.

De integratiecoördinator authenticeert en leest het aansluitingenendpoint
tweemaal, met een nieuwe login voor iedere uitlezing. Beide antwoorden
moeten een actief elektriciteitscontract bevestigen en overeenkomen met de
geconfigureerde verwachting voor het gascontract. Ontbrekende of ongeldige
contractgegevens die een betrouwbare vaststelling verhinderen, leiden veilig
tot een fout. Een expliciet lege gaslijst of uitsluitend inactieve
gascontracten kan afwezigheid bevestigen; een ontbrekende gaslijst niet.

Alleen opgeschoonde resultaten worden gerapporteerd; accountgegevens,
identifiers, tokens en artefacten worden niet gepubliceerd. Reguliere CI
blijft offline en gebruikt geen inloggegevens.
Deze smoketests controleren niet de volledige Home Assistant-configuratie
of iedere afzonderlijke entiteit.

### Live resultaten per veld

Elke API-uitlezing (eerste authenticatie en na vernieuwing) rapporteert
afzonderlijke elektriciteits- en gascontroles. De gasworkflow controleert
het EAN-formaat, aansluitcapaciteit, status/type, netwerkkosten, maximale
gascapaciteit, structuur van de meterlijst, de identifier, het type en het
aantal telwerken van iedere meter, en ondersteunde booleaanse vlaggen.
Voor elektriciteit worden daarnaast het aantal fasen, maximaal vermogen en
ondersteunde opwek- en opslagvelden gecontroleerd. Aantallen worden afgeleid
uit gevalideerde lijsten en niet geschat op basis van accountgegevens.
Capaciteitsaanduidingen worden gevalideerd als niet-lege tekst; er wordt
geen hoofdzekeringswaarde uit afgeleid. EAN-controles betreffen alleen
het formaat (18 ASCII-cijfers).

De resultaten omvatten alle expliciet actieve aansluitingen en hun meters.
De tijdstempel voor het begin van teruglevering (`levertTerugVanaf`) is
alleen van toepassing als de vlag `levertTerug` van de aansluiting expliciet
`true` is. Uitgeschakelde teruglevering geeft `SKIP (feed-in disabled)`;
een onbekende of onvolledige terugleverstatus kan geen PASS voor de datum
opleveren. Bij ingeschakelde teruglevering blijven de tijdzonebewuste
tijdstempelvalidatie en de verwerking van ontbrekende of ongeldige optionele
velden behouden.

Betekenis van de resultaten:

- `PASS`: het gecontroleerde veld bestaat en is geldig voor alle relevante records.
- `SKIP`: een optioneel veld ontbreekt/is null of de dienst is niet van
  toepassing. Gedeeltelijke beschikbaarheid telt niet als geslaagd.
- `WARN`: een aanwezig optioneel veld is ongeldig of een onbekend schemaveld
  is aangetroffen; onbekende sleutels en waarden worden nooit afgedrukt.
- `FAIL`: de verplichte EAN- of contract-/antwoordvalidatie is mislukt.
  De workflow eindigt met een niet-nul-exitcode. EAN is vereist voor de
  identiteit van elke actieve aansluiting.

De workflow voor uitsluitend elektriciteit slaat gasveldcontroles expliciet
over. Een geslaagde uitvoering met een gecombineerd account en
gaswaarschuwingen of overgeslagen controles betekent niet dat ieder
gasveld is gevalideerd. Controleer beide uitleessecties in het logboek.
Dit is validatie van aansluitings- en metermetadata, geen test van live
meterstanden, DSMR of de levenscyclus van Home Assistant-entiteiten.
De bestaande offline fixturetests controleren sensorstatussen en
eenhedentoewijzingen; er wordt geen echt API-antwoord opgeslagen.

Bij ongeldige optionele velden worden vaste categorieën van verwachte en
waargenomen typen gerapporteerd, nooit ruwe waarden of dynamische
sleutelnamen. Ongeldige vermeldingen in meterlijsten verbergen geen
controles van geldige nevengeschikte records. Onbekende contractvlaggen
worden gemeld als onvolledige dekking, ook als een ander actief contract
is bevestigd.

De beschikbaarheidscontrole voor het aantal meters beschrijft het afgeleide
sensoraantal (een geldige lege lijst kan nul opleveren). De
DSMR-identiteitskandidaatcontrole rapporteert of één actieve aansluiting en
één meter met geldige identifiers beschikbaar zijn; deze stelt geen
overeenkomst met een DSMR-apparaat vast. Meerdere kandidaten vereisen een
expliciete selectie en onvolledige identiteiten worden overgeslagen.
Faseaantal en capaciteitsaanduidingen worden waar aanwezig onafhankelijk
gecontroleerd. Het koppelen van de hoofdzekeringswaarde wordt expliciet
overgeslagen omdat geen geverifieerd veld met een expliciete waarde
beschikbaar is; de capaciteitsaanduiding wordt niet als zekeringwaarde
geïnterpreteerd.

Start om een revisie te verifiëren beide handmatige workflows op `main`
en inspecteer beide uitleessecties. Leg alleen links naar de
workflowuitvoeringen en opgeschoonde statussen vast in het trackingissue.
Een geslaagde job met optionele waarschuwingen of overgeslagen controles
bewijst niet dat die velden zijn geslaagd. Voeg nooit ruwe antwoorden toe.
