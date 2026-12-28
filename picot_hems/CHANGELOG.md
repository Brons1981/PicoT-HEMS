# 2.0.0-dev.349

- Haal de gekozen financiële week apart op als de limiet van het dashboardbericht is bereikt.
- Toon ook in dat geval dagbedragen, meetonderbouwing, eerdere weken en het terugverdienoverzicht.

# 2.0.0-dev.348

- De Zonnebonus kan starten met een lege jaarstand zodra Home Assistant bruikbare teruglevermetingen vanaf 1 januari 00.00 uur Nederlandse tijd levert.
- HEMS bewaart de gemeten jaaropening en telt nieuwe teruglevering ook na een herstart verder op.
- Bij ontbrekende metingen rond de jaaropening blijft de bonus onbevestigd. Een bekende totale terugleverstand kan nog steeds handmatig worden ingevoerd.

# 2.0.0-dev.347

- Reken vanaf 1 januari 2027 standaard met de marktprijs voor teruglevering. Tijdens de berekende zonuren van De Bilt kan de Zonnebonus de inkoopvergoeding van € 0,02/kWh toevoegen, binnen 7.500 kWh teruglevering per kalenderjaar.
- Reken 10% extra over de marktprijs plus inkoopvergoeding als de som positief is. Planner en financieel overzicht gebruiken dezelfde voorwaarden.
- Activeer de Zonnebonus in de HEMS-instellingen met een bekende jaarstand om de bonus in HEMS mee te rekenen. Vanaf 2027 zijn installatiecoördinaten daarvoor optioneel.

# 2.0.0-dev.346

- Geef bij herstel voorrang aan de lopende netlaadstap. Een eerdere, verlopen stap kan de verlenging binnen de bestaande deadline daardoor niet meer blokkeren.
- Behoud de aanvullende laaddoelen en het bestaande hoofdlaadvenster.
- Gebruik vanaf 1 januari 2027 om 00.00 uur Nederlandse tijd € 0,08802/kWh exclusief btw bij het afleiden van de terugleververgoeding. Planning en financiële rapportage gebruiken dezelfde berekening.
- De inkoopprijs komt uit Home Assistant. Controleer of Nord Pool voor leveringskwartieren vanaf 1 januari de nieuwe energiebelasting gebruikt in `additional_costs`.

# 2.0.0-dev.345

- Laat een lopende aanvullende laadbeurt bij herplanning doorlopen in direct aansluitende laadkwartieren als dat nodig is om het bestaande laaddoel op tijd te halen.
- Behoud de uiterste deadline van het aanvullende laaddoel en het geplande hoofdlaadvenster.

# 2.0.0-dev.344

- Vergelijk bij de overbrugging batterijondersteuning tijdens dure kwartieren, gevolgd door goedkoper netladen.
- Herbeoordeel een geplande stand-by als goedkoper bijladen vóór de volgende hoofdlaadbeurt mogelijk is. Behoud het hoofdlaadvenster, de laadverplichtingen en de eindlading.
- Toon de vermeden netafname, het extra bijladen en het verwachte voordeel op het dashboard.

# 2.0.0-dev.343

- Herstel het dagplan nadat de batterij 100% heeft bereikt, ook als een verlopen aanvullende laadopdracht nog openstaat.
- Bewaar oude laadopdrachten bij hun oorspronkelijke plan en bescherm lopende en toekomstige opdrachten.
- Geen planreset nodig. Deze update is alleen voor PicoT HEMS.

# 2.0.0-dev.342

- Kies het gunstigste EV-laadblok op netprijzen en aantoonbaar PV-overschot na huis en Zendure; geen algemene afhankelijkheid van batterijplannen.
- Vergelijk alle start- en eindgrenzen binnen de bekende prijshorizon, inclusief gedeeltelijke kwartieren. Ontbrekende prijzen blijven expliciet voorlopig.
- Behoud het batterijplan en de uitsluiting van batterijlevering aan de auto. Nieuwe adviezen vereisen geen gezamenlijke batterijbevestiging.
- Negeer niet-actieve historische marktrouteverwijzingen buiten de herstelde context bij oude gezamenlijke opdrachten; historie blijft behouden.
- Samen met Energy Devices 0.4.0-dev.18 installeren voor automatisch herstel van de gemelde blokkade en de nieuwe kostenuitleg.

# 2.0.0-dev.341

- Verwijder het blok voor handmatige PV-routekeuze, de keuzeberichten en de knop Maak een nieuw plan.
- Sluit een eerder opgeslagen, openstaand keuzeverzoek af met behoud van het bestaande laadplan. De normale automatische laadplanning blijft beschikbaar.

## 2.0.0-dev.340

- Kies uit vier standen, van Zelfverbruik tot Meer handel. Een wijziging vraagt direct een nieuwe planbeoordeling aan.
- Stel het handelsmaximum en de slijtagekosten apart in. Bestaande instellingen behouden bij overgang hun effectieve handelsmaximum.
- Vergelijk kleinere marktroutes als de maximale omvang niet past of minder oplevert.
- Ondersteun een optionele zonnebonus na expliciete configuratie.

# 2.0.0-dev.339

- Geef ED weer een laadvenster wanneer alleen de doorlopende batterijondersteuning voor het huis niet haalbaar is; het huis kan dan netstroom gebruiken.
- Reken die netafname mee in de volledige routekosten. Behoud laad- en terugleverdoelen, apparaatgrenzen en eindreserve, ook bij het vastzetten van het advies.
- Laad de auto via netstroom of beschikbare zon; de bestaande batterijuitsluiting voor EV blijft gelden.
- HC blijft dev.34. Geen planreset nodig. Vraag na de update opnieuw laadadvies aan in ED.

# 2.0.0-dev.338

- Toon bij een onderbouwd stand-byblok het verwachte huisverbruik, direct gebruikte zonne-energie, netafname en netkosten voor dat blok.
- Houd de kosten binnen het stand-byblok apart van de besparing over de volledige route inclusief later bijladen.
- Toon ontbrekende intervalgegevens als onbekend in plaats van nul. Planning en aansturing blijven gelijk.
- HC en ED ongewijzigd. Geen planreset nodig; de details verschijnen na een nieuwe volledige vergelijking.

# 2.0.0-dev.337

- Vergelijk een aaneengesloten stand-byblok op goedkopere kwartieren met batterijondersteuning en later aanvullen, inclusief omzettingsverliezen.
- Laat normale ondersteuning tot de SOC-ondergrens toe; het bereiken van 10% is geen tekort dat altijd vooraf voorkomen moet worden.
- Tel direct overschakelen vanuit de actuele batterijstand mee in de vergelijking.
- Toon op het dashboard ondersteuning tot, de SOC-ondergrens, het volgende laadmoment en alleen aantoonbare stand-bybesparing.
- HC en ED ongewijzigd. Geen planreset nodig; de nieuwe afweging geldt bij een volgende planvergelijking.

# 2.0.0-dev.336

- Vergelijk ook eerst ontladen en daarna aaneengesloten stand-by tot het laadvenster, met behoud van PV-, export- en laadgrenzen.
- Voorkom dat deze ontbrekende alternatieven onnodig vroege stand-by veroorzaken. Financiele selectieregels en SOC-grenzen blijven gelijk.
- HC en ED ongewijzigd. Geen planreset nodig; bestaande plannen veranderen pas bij een nieuwe vergelijking.

# 2.0.0-dev.335

- Pas de bestaande EUR 0.01-grens ook toe op marktroute-herzieningen: behoud het geldige bestaande plan bij een kleiner voordeel.
- Houd grote vergelijkingen leesbaar op het dashboard met de gekozen route, het bestaande plan en voorbeelden.
- Bewaar grote marktvergelijkingen verliesloos gecomprimeerd in de diagnose, inclusief invoer en alle uitkomsten.
- Behoud de wijzigingen uit dev.334. Geen planreset nodig; bestaande stand-byblokken worden niet achteraf verwijderd.

# 2.0.0-dev.334

- Gebruik geldige HC-energie-intervallen afzonderlijk; behoud de huishoudprognose voor onbekende intervallen. Belastingsvensters blijven beschikbaar zonder temperatuurgegevens.
- Vergelijk ook kortere aaneengesloten stand-byvensters over verschillende kwartierprijzen, met behoud van het hoofdlaadplan.
- Bewaar de compacte financiele vergelijking en afwijsredenen ook bij te grote diagnosegegevens.
- Werk ook HC bij naar dev.32 voor de gedeeltelijke prognose. Geen planreset nodig.

# 2.0.0-dev.333

- Voorkom extra stand-bykwartieren bij een totaal routevoordeel kleiner dan EUR 0.01: behoud het geldige bestaande overbruggingsplan.
- Kies bij financieel gelijkwaardige nieuwe overbruggingen eerst minder schakelingen. Noodzakelijk herstel en veiligheidsgrenzen blijven leidend.
- HC en ED ongewijzigd; geen planreset nodig. Bestaande stand-byblokken worden niet achteraf verwijderd.

# 2.0.0-dev.332

- Toon bij een ontbrekende HC-dagprognose de concrete oorzaak en de terugval op de huishoudprognose.
- Prognoseberekening en aansturing blijven ongewijzigd. HC blijft dev.28; geen planreset nodig.

# 2.0.0-dev.331

- Handel een gemeten volle batterij tijdens een laadsegment naar 100% af als bereikt laaddoel met NOM, zonder onnodige storingsmelding.
- Behoud bewijs voor planvoltooiing, EV-isolatie en lagere ingestelde SOC-bovengrenzen. Geen planreset nodig.

# 2.0.0-dev.330

- Neem de HC-dagprognose vooraf op in de laadplanning, met vervanging van het aantoonbare historische aircoverbruik.
- Behoud overige huisvraag, EV en CV-hulpverbruik; toon de reden wanneer de huisprognose als terugval wordt gebruikt.
- Installeer ook HC dev.27 voor publicatie van de prognose. Geen planreset nodig.

# 2.0.0-dev.329

- Herstel safe modus wanneer een noodzakelijk nieuw laadplan wordt afgewezen door vergelijking met de te lage eindvoorraad van een ongeldig bestaand plan.
- Behoud de financiele vergelijking bij geldige plannen en alle SOC- en vermogensgrenzen.
- Geen planreset nodig. HC en ED blijven ongewijzigd; de HC-dagprognose en telefoonmeldingen zijn geen onderdeel van deze reparatie.

# 2.0.0-dev.328

- Vraag standby aan wanneer een ontlaadsegment de SOC-ondergrens bereikt, in plaats van een normale reservegrens als uitvoeringsfout te tonen.
- Behoud SOC-beveiliging, bestaand laadplan en laadvensters; toon de wachtstatus op het dashboard.
- Geen planreset nodig. ED en HC blijven ongewijzigd.

# 2.0.0-dev.327

- Herstel terugval bij overbrugging tussen twee hoofdlaadblokken nadat het eerste blok is afgelopen.
- Bescherm lopende en toekomstige hoofdlaadblokken ongewijzigd; bewaar verstreken blokken in de historie.
- Geen planreset nodig. ED en HC blijven ongewijzigd.

# 2.0.0-dev.326

- Toon de verwachte totale stroomkosten van het actieve plan, ook na herstel van het SOC-doel.
- Splits netinkoop en terugleveropbrengst uit en vermeld de exacte prognoseperiode.
- Bewaar de kostenprognose bij hetzelfde plan; neem geen oude kosten over bij een nieuw plan.
- Geen planreset nodig. Kosten verschijnen na een nieuwe planberekening; bestaande prognoses zonder kosten blijven expliciet onbekend.

# 2.0.0-dev.325

- Vergelijk de totale kosten van huis, EV en batterij en verplaats het batterijladen als de combinatie goedkoper is.
- Behoud het dagelijkse 100%-doel en de vereiste eindreserve; vergelijk alle beschikbare prijsgrenzen.
- Leg na expliciete acceptatie de gekozen batterijroute vast voordat ED mag starten.
- Vereist ED 0.4.0-dev.14. Installeer eerst ED, daarna HEMS en vraag nieuw laadadvies aan. Geen planreset nodig.

# 2.0.0-dev.324

- Beschrijf op Planning wat het actieve plan gaat doen: zonne-energie naar de batterij, resterende zonne-energie voor huisverbruik/teruglevering, netlaadhoeveelheden en laadvensters.
- Toon het verwachte moment waarop 100% wordt bereikt vanuit de planprognose, met datum en tijd en zonder een deadline als voorspelling te gebruiken.
- Leg stand-byperioden uit; toon alleen een financieel voordeel tegenover batterijondersteuning bij een aantoonbaar vergelijkbare totale-routeberekening.
- Behoud gedateerde planuitleg bij dezelfde planidentiteit, ook na herstart. Ontbrekende gegevens worden niet als nul of besparing weergegeven.
- Geen wijziging aan plankeuze of aansturing, geen planreset nodig. Voor bestaande plannen volgen nieuwe prognosegegevens bij een volgende planberekening. Home Climate blijft dev.24.

# 2.0.0-dev.323

- Beoordeel optionele laadherzieningen op totale routekosten bij gelijke eindvoorraad; een lagere laadprijs alleen mag geen duurder totaalplan laten winnen.
- Behoud het geldige bestaande plan bij minder dan 1 cent voordeel; noodzakelijk herstel en lopend laden blijven beschermd.
- Toon direct waarom een plan is gekozen of behouden, met vergelijkbare kosten, beoordelingstijd en SOC-/PV-/verbruiks-/EV-uitgangspunten.
- Bewaar de uitleg over herstarts heen, uitsluitend bij dezelfde planidentiteit. Geen verzonnen besparing bij ontbrekend of onvergelijkbaar bewijs.
- Geen planreset nodig. Uitleg voor bestaande plannen zonder opgeslagen bewijs volgt bij een nieuwe beoordeling. Home Climate blijft dev.24.

# 2.0.0-dev.322

- Behoud de huidige NOM-/uitvoeringsactie bij een onopgeloste toekomstige planning alleen zolang actueel fysiek bewijs dit toestaat; doelen en foutredenen blijven zichtbaar.
- Leg nachtelijke routekeuzes eenmaal vast in Planning Input, zodat een planningsronde overal dezelfde toestemming gebruikt.
- Laat uitvoering na herstart wachten op verse plantoestemming en begrens tijdelijk bewijs ook bij de start van een nieuw dagdoel.
- Breng vergelijkbare herstelbeslissingen samen en gebruik een meldingsroute met exacte oorzaken, zonder dubbele meldingen tijdens normaal wachten.
- Voeg regressies toe voor opeenvolgende storingen, herstart, daggrens en bevestigde 100% SOC. Geen planreset nodig; Home Climate blijft dev.24.

# 2.0.0-dev.321

- Behoud de aaneengesloten NOM-blokken uit de oorspronkelijke dagroute bij herstel na een voltooid laadhoofddoel.
- Corrigeer een al opgeslagen dev.320-herstelroute automatisch zodra de oorspronkelijke route veilig kan worden gevalideerd; geen nieuwe planreset nodig.
- Activeer geen geannuleerde laad-, export-, reserve- of handelsopdrachten opnieuw. Voltooiingsbewijs en uitvoeringsbeveiligingen blijven behouden.
- Behoud het huidige uitvoerbare plan als de optionele correctie niet kan worden toegepast. Home Climate blijft dev.24.

# 2.0.0-dev.320

- Herstel het resterende uitvoeringsplan automatisch nadat 100% SOC historisch is bevestigd, ook zonder bekende volgende laadsessie.
- Herstel een ontbrekende actieve route na gebruik van de herstelknop zonder het voltooide dagdoel opnieuw te openen.
- Behoud voltooiingsbewijs, historie, onafhankelijke plandelen en uitvoeringsbeveiligingen.
- Benoem de oorzaak, ontbrekende invoer en automatische vervolgstap in foutmeldingen.
- Geen nieuwe planreset nodig; het herstel volgt automatisch na opstart zodra de benodigde gegevens beschikbaar zijn. Home Climate blijft dev.24.

# 2.0.0-dev.319

- Herstel de onterechte 0%-melding bij een behouden plan: de uitvoeringsstatus volgt de echte uitvoeringsrecords.
- Blijf werkelijke blokkades en Zendure-fouten met hun reden tonen.
- Gebruik dezelfde kleuren in planvergelijking, historie en prijsbalk; netladen is rood.
- Geen wijziging aan planning of aansturing; geen planreset nodig. Home Climate blijft dev.24.

# 2.0.0-dev.318

- Vereenvoudig het dashboard: ongebruikte panelen en geneste uitklapvelden weg.
- Plaats Maak een nieuw plan bovenaan en toon concrete fouten direct.
- Vergelijk aangeboden routes grafisch bij de keuzeknoppen; markeer verschillen en verouderde voorstellen.
- Geef de specifieke HC-meetfout door. Werk ook Home Climate bij naar dev.24.
- Plannerbeleid blijft gelijk; een planreset is niet nodig.

# 2.0.0-dev.317

- Vergelijk het huidige plan met eerdere opgeslagen plannen in het dashboard.
- Toon tijden, batterijmodi en vastgelegde wijzigingsredenen; onderscheid het teruggezette uur met UTC-offsets.
- Publiceer het actuele plan en zijn SOC-prognose samen voordat de nieuwe-planmelding wordt verstuurd.
- Laat financieel rekenwerk de actuele planweergave niet meer ophouden of terugzetten.
- Behoud geldige planhistorie als een oud record onvolledig is.
- Plannerbeleid en Home Climate blijven ongewijzigd; opnieuw berekenen is voor deze update niet nodig.

# 2.0.0-dev.316

- Herstel onterecht nachtelijk NOM bij vrijgegeven overbruggingsblokken zonder PV-overschot.
- Ververs de actuele batterijmodus onafhankelijk van de planner, ook tijdens invoer of tekstselectie.
- Toon de leeftijd van de modusmeting en voorkom dat oudere metingen nieuwere overschrijven.
- Geef stand-by een eigen kleur en legenda in de tijdlijn.
- Gebruik na installatie eenmalig Planning opnieuw berekenen voor een reeds opgeslagen foutief NOM-venster.
- Home Climate blijft op 0.1.0-dev.23; bestaande laadbescherming en dagdoelen blijven behouden.

# 2.0.0-dev.315

- Beoordeel maximaal vijf HC-energieplannen met prijzen, batterijruimte en bestaande verplichtingen.
- Publiceer een energievooruitblik en afwijzingsvoorwaarden voor nieuwe HC-voorstellen.
- Verleen bij extra bijladen pas starttoestemming na vastlegging en herbeoordeling.
- Verwerk herleidbare verwarmingsprofielen zonder apparaatkennis in MEP.
- Behoud de dev.314-reparatie voor planherstel na middernacht.
- Gebruik samen met Home Climate 0.1.0-dev.23; werk HEMS eerst bij.

# 2.0.0-dev.314

- Herstel de koppeling met een nog geldig vervolgplan wanneer de oorspronkelijke laadopdracht na middernacht is verlopen.
- Voorkom hierdoor onterechte terugval door active_daily_main_plan_owner_not_restored.
- Behoud geplande laadeindtijden en dagdoelen: geen automatisch doorladen of onterecht voltooid melden.
- Het opslagformaat blijft ongewijzigd.

# 2.0.0-dev.313

- Kies een aangeboden PV-route voor één laadopdracht; PicoT controleert de haalbaarheid opnieuw met actuele gegevens.
- Behoud die voorkeur bij economische herplanning en meld een beter alternatief ter heroverweging.
- Noodzakelijk herstel voor reserve en laaddoel blijft mogelijk met uitleg en behoud van de voorkeur.
- Geef de keuze via 'Laat PicoT weer kiezen' terug aan PicoT voor dezelfde laadopdracht.
- Ondersteun keuzemeldingen via de HA-app met een teksthelper en de nieuwe routekeuze-blueprint; zie docs/route-choice-notifications.md voor de eenmalige instelling.
- De financiële berekening en de besproken EUR 0,10-drempel zijn niet gewijzigd.

# 2.0.0-dev.312

- Hergebruik ongewijzigde plangegevens om herhaald inlezen tijdens opstarten en berekeningen te verminderen.
- Ververs de leesversie bij bestandswijzigingen en behoud afzonderlijke schrijfgegevens.
- Behoud plannerbeslissingen en actuele broncontroles; de leesversie houdt extra geheugen vast.

# 2.0.0-dev.311

- Splits opstartmetingen verder uit voor voorbereiding, planovergangen en bronpublicatie.
- Toon concretere stappen in de bestaande opstartbalk om vertragingen te lokaliseren.
- Behoud plannerlogica, actuele gegevenscontroles en batterijaansturing.

# 2.0.0-dev.310

- Toon echte opstartfasen en verstreken tijd in de bestaande statusbalk met groene voortgang.
- Behandel wachten op de eerste berekening niet meer als een verbroken realtimeverbinding.
- Leg de duur per opstartfase vast om lange opstarttijden gericht te onderzoeken.
- Behoud bestaande planner- en batterijaansturing.

# 2.0.0-dev.309

- Bewaar huisverbruikmetingen ook tijdens planningsberekeningen en voorkom administratieve meetgaten.
- Herstel financiele reconstructie bij meer dan twintig meetgaten; echte ontbrekende brongegevens blijven gemarkeerd.
- Toon complete afgeleide resultaten als geldig, zonder uitroepteken of benaderingsteken; behoud de onderbouwing.
- Behoud geldige resultaten tot het laatste afgesloten kwartier wanneer alleen het lopende huisverbruikkwartier nog open is.

# 2.0.0-dev.308

- Laat toekomstige aanvullende laadopdrachten vervallen als een volledig doorgerekende vervangende route ze niet meer nodig heeft.
- Voorkom dat oude laaddoelen aan ongerelateerde NOM worden gekoppeld of losse netlaadkwartieren achterblijven.
- Behoud dagdoelen, reserve, lopend laden en vastgelegde marktexport; bewaar vervallen opdrachten bij herstart.
- Nachtelijk hoofdnetladen blijft mogelijk wanneer de volledige vergelijking daarvoor kiest.

# 2.0.0-dev.307

- Eigen fout-, terugval- en herstelmeldingen via HA-events en centrale iPhone-blueprint.
- Meldingen ontdubbeld, bewaard bij herstart en buiten de regelcyclus verzonden.

# Changelog

## 2.0.0-dev.306

- Toon ontvangstbevestiging en werkelijke voortgang bij het maken van diagnosebestanden.
- Maak de ZIP op de achtergrond en toon daarna downloadvoortgang in MB.
- Meld verbindingsfouten en bied opnieuw proberen; voorkom dubbele gelijktijdige exports.

## 2.0.0-dev.305

- Hervat het plan na bevestigd EV-sluipverbruik in plaats van blijvend standby.
- Toon een duidelijke melding wanneer EV-beveiliging het plan overschrijft.
- Houd EV-isolatie actief zolang herstel van P1-correctie nog wordt gecontroleerd.
- Werk Energy Devices ook bij naar 0.4.0-dev.10.

## 2.0.0-dev.304

- Maak PV-bijladen na het dagelijkse laadblok aaneengesloten tussen het eerste en laatste verwachte zonne-overschot.
- Voorkom onnodig schakelen tussen NOM en alleen ontladen bij tijdelijke tekorten binnen het zonnevenster; behoud bestaande laadacties en beveiligingen.
- Gebruik na bijwerken Planning opnieuw berekenen om een versnipperd bestaand plan opnieuw op te bouwen.

## 2.0.0-dev.303

- Behoud PV-bijladen na het bereiken van het dagelijkse 100%-doel, ook bij volledig herberekenen.
- Plan NOM in latere vrije kwartieren met verwacht PV-overschot; neem dit mee in uitvoering en SOC-prognose zonder het hoofdlaadblok te verlengen.
- Behoud bestaande laadacties, EV-isolatie en marktroutebeveiligingen. Gebruik na bijwerken Planning opnieuw berekenen voor een bestaand plan.

## 2.0.0-dev.302

- Kies alleen slim ontladen voor vrijgekomen netlaadkwartieren zonder verwacht PV-overschot; behoud NOM waar de ingestelde Solcast-basis meer PV dan totale belasting voorspelt.
- Gebruik dezelfde regel in de vrijgaveproef en plankeuze, inclusief EV-verbruik in de totale belasting.
- Bestaande opgeslagen plannen worden niet omgelabeld. Gebruik Planning opnieuw berekenen om de huidige indeling opnieuw te laten beoordelen.

## 2.0.0-dev.301

- Houd EV-laadvraag buiten batterijondersteuning, ook bij ontbrekende of ongecorrigeerde regelmetingen.
- Bewaar de EV-ontlaadbeveiliging na herstart en respecteer handmatige bediening.
- Herbeoordeel te lange toekomstige netlaadblokken met actuele SOC en de verwachte toekomstige laadbehoefte; behoud dagdoelen, reserve en bescherming van lopend laden.
- Kies een goedkoper, korter laadblok wanneer de canonieke vergelijking aantoonbaar voordeel bewijst. Werk Energy Devices bij naar 0.4.0-dev.9.

## 2.0.0-dev.300

- Bereken EV-laadadvies met eindtijd en resterende kWh vanuit Energy Devices 0.4.0-dev.7.
- Vergelijk aaneengesloten laadblokken met de bestaande simulatie, tarieven en Evaluation; behoud het batterijplan en de verwachte batterijvoorraad.
- Toon voorlopig advies bij gedeeltelijke prijs- of plandekking en onderscheid een onhaalbare eindtijd van ontbrekende gegevens.
- Verwerk exacte gedeeltelijke kwartieren en tijdzoneovergangen. Alleen advies: geen automatische EV-uitvoering of wijziging van batterijcommitments.

## 2.0.0-dev.299

- Verhelpt een crash wanneer uitvoeringsresultaten na tussentijdse runtime-observaties worden verwerkt.
- Slaat succesvolle eigen opdrachten op vóór monitorverwerking, zodat een daaropvolgende fout ze na herstart niet als handmatige wijziging aanmerkt.
- Behoudt bestaande EV-, planning- en fallbackregels. Een reeds actieve handmatige blokkering wordt niet automatisch vrijgegeven.

## 2.0.0-dev.298

- Licht dashboard met Vandaag, Historie en Financieel; overige schermen via Instellingen & diagnose.
- Solcast op Vandaag en een centrale statusmelding; schakelhistorie standaard vandaag, meer dagen oproepbaar.
- SOC onder de 48-uursprijsgrafiek: lege kwartierstaven, groene werkelijke vulling en gele verwachting met behouden prognosehistorie.
- Verversen behoudt invoer, tabkeuze, open toelichtingen en toetsenbordfocus. Nieuwe invoer tijdens opslaan blijft onopgeslagen behouden.
- Bestaande berekeningen, financiële dagbedragen, voorraad, planning en uitvoering blijven ongewijzigd.

## 2.0.0-dev.297

- Kolom geschatte batterijwaarde met één aanklikbare toelichting bij de titel.
- Afzonderlijke bruto eigenverbruiksschatting na minimumreserve en ontlaadverlies, tegen de gemiddelde inkoopprijs van de komende 24 uur.
- Onvoldoende prijs- of SOC-bewijs toont een streepje; verse uitlezing van een gelijkblijvende SOC blijft geldig.
- Bestaande financiële bedragen, voorraadkosten, weektotalen en terugverdientijd ongewijzigd; geen historische aanvulling of zonnebonus.

## 2.0.0-dev.296

- Rustig, licht financieel weekoverzicht met afzonderlijke kwaliteitsicoontjes per bedrag en oproepbare eerdere weken.
- Uitklapbare meetonderbouwing behouden bij automatisch verversen; historische bedragen herkenbaar houden zonder herberekening.
- Herkomst van huisverbruik per dag tonen: PV geel, net rood, batterij groen.
- Zendure-terugverdienvoortgang met afzonderlijke tijdschatting op basis van 28 volledige meetdagen; geen schatting bij ontbrekende of kortere perioden.
- Bestaande financiële berekeningen, opgeslagen dagbedragen, planning en voorraad ongewijzigd; zonnebonus niet meegerekend.

## 2.0.0-dev.295

- Runtime Monitor en planner dezelfde chronologische reparatievolgorde laten gebruiken wanneer meerdere dagdoelen tekortschieten.
- Een eerdere uitgestelde laadopdracht niet overslaan en daarna reparatie van morgen laten blokkeren.
- Alleen uitstelbare tekorten laten het bestaande plan staan; 3%-grens, herstelbewijs, dagdoel en minimumreserve behouden.

## 2.0.0-dev.294

- Oude bridge-overgangen niet binnen nieuwe hoofdlaadsegmenten kopiëren; dubbele segment-ID’s en ongeldige planbinding voorkomen.
- Verse EV-metingen onafhankelijk van regelterugval verwerken; bij RAW-terugval batterijondersteuning correct blijven simuleren.
- Recente huisbelasting bij beperkte historie bewaken met de ingestelde basislast en voldoende meetdekking; herstelbewijs en SOC-grenzen behouden.

## 2.0.0-dev.293

- Bij ingeschakelde EV-koppeling dezelfde historische EV-dekking eisen tijdens en na een sessie, ook bij een ontbrekend snapshot.
- Oude ongeclassificeerde belasting niet opnieuw als huisverbruik toelaten; bij onvoldoende gedekte historie de ingestelde basislast gebruiken.
- Actuele huisvraag en afzonderlijk geïdentificeerde EV-metingen behouden.

## 2.0.0-dev.292

- Na een planreset geen toekomstige opdrachten overnemen uit uitsluitend historische, afgeronde dagplannen.
- Bewijs van behaalde dagdoelen behouden; openstaande dagopdrachten en bestaande marktroutebindingen blijven beschermd.

## 2.0.0-dev.291

- Kleine voorspelde tekorten alleen uitstellen met bewezen herstelruimte; fysieke SOC-reserve en 100%-dagdoel blijven behouden.
- Overbodige netlaadblokken zonder batterijopslag vervangen door passende huishoudondersteuning.
- Oude bridge-bijdragen bij planherziening opnieuw beoordelen en herkenbaar houden.
- Eerder geïdentificeerde EV-belasting buiten de huishoudbasis houden, ook na uitschakelen van de policy.
- Na installatie eenmaal **Maak een nieuw plan** gebruiken voor bestaande plannen uit eerdere versies.

## 2.0.0-dev.290

- Optionele sessievoorkennis via Energy Devices-snapshot in bestaande Planning Input.
- Geplande belasting eenmaal toevoegen, begrensd door resterende energie en bevestigde eindtijd.
- Sessiewijzigingen via de bestaande 30s-materialiteit en canonieke Runtime Monitor/MEP-keten.
- Fysieke RAW blijft intact; opslaguitsluiting alleen bij afzonderlijke verse ingeschakelde regelpolicy.
- Normale energieaftelling en snapshot-heartbeats veroorzaken geen sessieherplanning.


## 2.0.0-dev.289

- Maak een nieuw plan is nu een expliciete herstelreset: bestaande laad- en marktplannen worden gearchiveerd en losgelaten; planning start opnieuw met actuele gegevens.
- Een aantoonbaar onhaalbaar huidig dagdoel blokkeert na die reset de volgende dag niet. Het blijft geregistreerd als niet behaald, zonder fictieve SOC-completion.
- Bewezen dagdoelen, meetgeschiedenis, fysieke grenzen en de aparte handmatige modusoverride blijven behouden. @gielz blijft origineel.

## 2.0.0-dev.288

- Herstelt updateherkenning: de versie gebruikt weer het bestaande dev.N-formaat dat Home Assistant als nieuwer herkent.
- De getoetste EV-functies van evtest.2 blijven gelijk. @gielz blijft origineel; functies standaard uit.
- Regressiecontrole gebruikt dezelfde AwesomeVersion-versievergelijker als Home Assistant.

## 2.0.0-dev.287-evtest.2

- Correctie van de testrelease: @gielz blijft volledig origineel; de gewijzigde vendor-automatisering en installatieopdracht zijn verwijderd.
- Alleen de bestaande CT REST-ingang krijgt de Energy Devices-regelwaarde. HEMS blijft RAW en het afzonderlijke beleidssnapshot gebruiken.
- Meetuitval en eventuele HomeWizard-terugval volgen het originele @gielz-gedrag; deze beperkingen staan in de handleiding.

## 2.0.0-dev.287-evtest.1

- Optionele actuele EV-belasting en afzonderlijk batterijondersteuningsbeleid via Energy Devices; fysieke RAW-P1 blijft leidend.
- MEP, brugtekorten, financiële afrekening en commitments verwerken dezelfde fysieke en uitgesloten energiestromen.
- Geïdentificeerde EV-metingen worden niet dubbel in de huishoudprognose geteld. Geen sessieplanning; actuele EV wordt maximaal 15 minuten doorgetrokken.
- Experimentele gezamenlijke testversie: functies standaard uit, offline gecontroleerd; nog geen live stabiliteitsbewijs.

## 2.0.0-dev.286

- Lopend snel laden blijft beschermd tot de bestaande eindtijd of werkelijk 100% SOC, ook bij normale huisbelasting.
- Optionele vermindering of vervanging vraagt minstens één cent expliciet berekend voordeel; noodzakelijk aanvullend laden blijft mogelijk.
- Voorkomt de drie onnodige reductietriggers uit de diagnose van 6 oktober. Het laadmodel bij hoge SOC volgt afzonderlijk.

## 2.0.0-dev.285

- Voorkomt dat een hersteld meetgat van maximaal 2 seconden in de batterij- of netexportmeting een lopende marktroute afbreekt.
- Geldig gemeten export blijft behouden; energie tijdens meetgaten krijgt een aparte schatting en bovengrens. Maximaal 5 Wh gezamenlijke onzekerheid; de bovengrens telt mee voor het exportbudget.
- Grotere, niet herstelde of onbegrensde meetgaten blijven een stop veroorzaken. Laadplanning, marktselectie en EV-aansturing blijven gelijk.

## 2.0.0-dev.284

- Bouwt automatisch een aparte kalenderhistorie van huisverbruik op, met maandag t/m zondag, werkdagen/weekenden, kwartierprofielen en meetdekking. Bestaande metingen worden hervatbaar meegenomen.
- Tab Historie toont dagsommen, weekdaggemiddelden en een retrospectieve vergelijking met de huidige verbruiksprognose. De aparte registratie staat ook in de diagnose-ZIP.
- De planner blijft de huidige 14-dagenmethode gebruiken. De kalenderregistratie werkt in een afzonderlijk begrensd proces; meetgaten worden niet opgevuld.

## 2.0.0-dev.283

- Nieuwe optie `solcast_planning_basis`: lower, mean-lower-central, central of upper. Het gemiddelde blijft de standaard.
- Laadplanning, beoordeling van korter netladen en marktherstel gebruiken dezelfde ingestelde prognosebasis; originele scenario’s blijven behouden.
- Nieuwe plannen bewaren de gekozen basis voor diagnose. Na wijzigen en herstarten kan Planning opnieuw berekenen een bestaand dagplan opnieuw beoordelen.

## 2.0.0-dev.282

- Herstelt de toelating van een marktroute wanneer volledig betaald laadherstel tot 100% eindigt met meer batterijvoorraad dan het ongewijzigde dagplan.
- Alle herstelkosten tellen mee; extra voorraad krijgt geen financiële waarde. Werkelijk 100%, reserve en winsttoets blijven verplicht.
- De Solcast-keuze en dagelijkse laadplanning blijven ongewijzigd.

## 2.0.0-dev.281

- Nieuwe marktroutes vallen na de hoofdlaadroute van de eigen dag tot lokale middernacht. Toelating wacht op de prijzen en aantoonbaar laadherstel van de volgende dag.
- De bestaande financiële vergelijking kiest binnen dat venster; herstelkosten, reserve en afzonderlijke 100%-dagdoelen blijven gelden. Er wordt niet vooraf een ochtendroute voor morgen vastgelegd.
- Een eerder opgeslagen, nog niet begonnen ochtendroute kan eenmalig worden vrijgegeven voor beoordeling binnen het nieuwe venster. Dezelfde dagopdracht en maximaal het resterende exportbudget blijven behouden, ook na herstart.
- Begonnen of afgesloten handel wordt niet heropend. Een mislukte overgang behoudt het bestaande plan en de historie.

## 2.0.0-dev.280

- De bestaande knop heet **Planning opnieuw berekenen** en herberekent nu werkelijk de opgeslagen dagplannen. De oude reset bereikte alleen de eerdere commitmentregistratie.
- Dagdoelen, behaalde 100%-doelen, marktopdrachten en historie blijven behouden. Een geldige vervanger wordt via de bestaande MEP-keten gekozen en samen met de verzoekstatus opgeslagen.
- Het verzoek blijft na een herstart beschikbaar en dubbele klikken starten geen tweede herberekening. Het dashboard toont of de aanvraag is verwerkt, niet van toepassing is of is mislukt.
- Een mislukte herberekening wist het bestaande plan niet. Een aantoonbaar geldige uitvoering blijft beschikbaar; de bestaande veiligheidscontroles blijven gelden. Het dashboard koppelt geen SOC-lijn van een niet opgeslagen vervanger aan het behouden plan.
- Bij bestaande tekorten op beide dagen kan vandaag eerst worden hersteld en morgen daarna. De afzonderlijke 100%-doelen en bescherming van lopend netladen blijven vereist.
- Een eerder opgeslagen plan wordt na installatie niet automatisch herbouwd. Gebruik daarvoor eenmalig **Planning opnieuw berekenen**. De diagnose-replay vervangt de oude nacht-NOM en standby, met behoud van marktroute en een haalbaar 100%-dagdoel.

## 2.0.0-dev.279

- Een marktvariant zonder voldoende herstelbewijs blokkeert niet meer alle geldige alternatieven. PicoT vergelijkt herstel en financieel resultaat per kandidaat, met aantoonbaar gelijke voorraad en herstelgrens.
- Volledige combinaties van laden en export blijven beschikbaar voor de bestaande eindvergelijking. Een voorselectie op alleen laadkosten kan een geldige marktroute niet meer verdringen.
- De afsluiting van een oude exportopdracht overschrijft geen geldige nieuwe laad- of ontlaadactie. Ontbrekende afsluitmetingen blijven zichtbaar, ook na een herstart.
- Lokale overbrugging behoudt de omliggende modi. Extra NOM vraagt verwacht PV-overschot; standby vraagt een zelfstandige huishoudelijke reden en wordt niet toegevoegd om alleen export mogelijk te maken.
- Een uitsluitend toekomstig onhaalbaar dagdoel onderbreekt geen aantoonbaar geldige huidige uitvoering. Het toekomstige doel blijft zichtbaar onopgelost; de bestaande reserve-, veiligheids- en 100%-controles blijven gelden.
- De opgenomen situatie van 28 september behoudt in de replay de eerdere route zonder extra nacht-NOM of exportgerichte standby. Lokale verificatie: 1.869 tests geslaagd, één bestaande optionele test overgeslagen; livegedrag volgt na installatie.

## 2.0.0-dev.278

- Herstelt een leeg dashboard bij grote marktroutevergelijkingen. Gedeelde bronverwijzingen worden compact en verliesvrij doorgegeven; alle alternatieven, bedragen en afwijsredenen blijven beschikbaar.
- De volledige vergelijking staat eenmaal in het webantwoord. In de diagnose van 28 september daalt het plandeel van 10,5 naar 1,93 miljoen tekens, binnen de bestaande grens van 8 miljoen.
- Bij te veel extra schermdetail blijven het actieve plan, de segmenten en de uitvoeringsstatus zichtbaar. Een melding legt uit dat een deel van de extra informatie niet wordt getoond.
- MEP, planselectie, aansturing en financiële meetverwerking blijven ongewijzigd. Werkelijke meetgaten blijven als onvolledig herkenbaar.

## 2.0.0-dev.277

- Financiële nacalculatie herstelt ontbrekend huisverbruik met de bestaande volledige kwartierbalans. Een korte negatieve deelbalans laat een geldig kwartier niet meer verdwijnen; afgeleide energie wordt eenmaal meegeteld.
- Nachtelijke PV-afleiding gebruikt de geregistreerde dag/nachtstatus van Home Assistant. Historische zonattributen die Home Assistant niet bewaart, zijn daarvoor niet meer nodig.
- Afgeleide bedragen blijven herkenbaar. Onvolledige bronnen, negatieve volledige kwartieren en nog niet gesloten kwartieren blijven onbekend.
- Herstelt in de diagnose van 27 september alle negen financiële bedragen van vandaag. Oude nachtgegevens moeten na installatie uit Home Assistant beschikbaar komen.
- MEP, oorspronkelijke metingen, financiële tariefformules, planningvoorraad en de strikte netlaadterugblik blijven ongewijzigd.

## 2.0.0-dev.276

- Een herstelvraag van vandaag heropent niet de marktroute na de laadopdracht van morgen. Dagelijkse laadopdrachten en de volledige fysieke SOC-controle blijven behouden.
- Behoud, inkorten en verwijderen worden financieel vergeleken tot het relevante laadherstel. De hoogste eindvoorraad aan het einde van morgen bepaalt niet meer welke alternatieven mogen meedoen.
- Nieuwe marktroutes wachten op bekende herstelprijzen, vergelijkbaar herstel en een positieve bijdrage na herstelkosten en ingestelde slijtage. Het gewone laadplan kan tijdens het wachten doorgaan.
- Eerste toelating en herziening gebruiken dezelfde financiële grondslag. De bestaande hersteloptie stelt voortaan alleen een aanvullende minimale nettomarge in; de toelichting in het instellingenscherm is aangepast.
- Ontbrekend economisch bewijs alleen wist geen geldige bestaande route. Een reeds verwijderde marktopdracht wordt door deze update niet automatisch opnieuw geopend.

## 2.0.0-dev.275

- Herstelt onterechte terugval na het verwijderen van de laatste marktroute: de herberekening behoudt alle werkelijke planovergangen, ook buiten klokkwartieren.
- Werkelijke gaten blijven afgewezen. Moduskeuze, financiële berekening en marktselectie blijven ongewijzigd.

## 2.0.0-dev.274

- Financiële nacalculatie kan ontbrekende nacht-PV met zonhistorie afleiden en korte PV-/batterijonderbrekingen begrensd aanvullen.
- Ontbrekend huisverbruik kan uit de geïntegreerde energiebalans worden afgeleid. Afgeleide bedragen krijgen ≈, bronperioden en uitleg over onzekerheid.
- Ontbrekende zonhistorie en resterende meetgaten blijven zichtbaar; onbekende bedragen worden niet als nul getoond.
- De bestaande achtergrondberekening verwerkt vandaag en gisteren. Oorspronkelijke metingen, planningvoorraad, MEP en de strikte terugblik blijven behouden.

## 2.0.0-dev.273

- Financiële historie en bestaande totalen blijven zichtbaar als het resultaat van de huidige dag onvolledig is.
- Netinkoop, teruglevering en het gezamenlijke energieresultaat worden afzonderlijk getoond zodra hun eigen metingen en prijzen compleet zijn.
- Ontbrekende batterij- en PicoT-voordelen blijven onbekend. Het tabblad toont welke bronnen en meetperioden ontbreken en hoeveel dagen meetellen in de totalen.
- De oorspronkelijke numerieke historie en voorraadkosten voor planning blijven behouden; ontbrekende metingen worden niet ingevuld.

## 2.0.0-dev.272

- Bij herplanning tijdens beschermd netladen biedt PicoT behoud en ononderbroken verlenging van het laadblok aan, ook als latere PV op papier het dagdoel kan halen.
- Herstelt de kandidaatuitputting achter de onderbreking rond 15:25 op 26 september. De replay kiest nu doorladen; de bestaande financiële selectie bepaalt de beste geldige optie.
- De schakelhistorie toont de werkelijke uitvoeringsreden. De afzonderlijke plankeuzereden blijft beschikbaar in de diagnose.
- Het 100%-dagdoel, andere beschermde intervallen en de bestaande financiële regels blijven gelden. Het financiële tabblad volgt als afzonderlijk herstelpunt.

## 2.0.0-dev.271

- Herstelt de NOM-terugval bij overbrugging: omzetting van export naar NOM wist ook het exportdoel.
- Bestaande marktroutes kunnen bij een toegelaten herplanning behouden, ingekort of verwijderd worden, met aanvullend laden als dat voordeliger is.
- Financiële selectie vergelijkt de resterende uren van vandaag én morgen, inclusief laadkosten, ingestelde slijtage en gelijkwaardige eindvoorraad. Dagdoelen, reserve en bescherming van lopend laden blijven vereist.
- Ontbrekende prijzen, prognosedekking of een nog ongebonden dagdoel leveren geen fictief financieel voordeel op; een geldige uitvoering en toegelaten laadreparatie blijven mogelijk.
- Dashboard en diagnose tonen de financiële alternatieven en afwijsredenen. Geselecteerde revisies bewaren het oorspronkelijke dagbudget en de uitvoeringshistorie, ook na herstart.
- Het afzonderlijke onderzoek naar de schakelingen rond 15:25–15:31 is geen onderdeel van deze release. Dev.268 blijft de afgesproken eerste terugvalbasis.

## 2.0.0-dev.270

- Herstelt een plannercrash na voltooiing van het dagdoel bij een gecombineerd laad- en marktplan zonder bekende volgende hoofdlaadsessie.
- De overbruggingscontrole volgt de bewaarde laadherkomst; bestaande plannen en voltooide dagdoelen blijven behouden.
- Ontbrekende herkomst wordt expliciet gemeld zonder StopIteration-crash. Laadbeleid, prijsselectie en PV-terugval blijven ongewijzigd.

## 2.0.0-dev.269

- Bij ontbrekende actuele PV kan vijf minuten betrouwbaar Shelly- en batterijbewijs een vermindering van netladen laten beoordelen.
- Het 100%-dagdoel, de reserve en de bestaande volledige MEP-planvergelijking blijven vereist; vrijgekomen laadintervallen worden NOM.
- Ontbrekende PV blijft onbekend. Ongeldige of verouderde bronnen en actieve belastingbescherming blokkeren de terugval.
- Diagnose bevat het onafhankelijke netbalansbewijs en de revisiereden. Dev.268 is de eerste terugvalbasis.

## 2.0.0-dev.268

- Afgewezen huisverbruiksmetingen krijgen een aparte registratie met bronwaarden, brontijden en afwijsreden in de diagnose-download.
- Registratie begrensd op 16 MiB; bestaande gegevens blijven behouden en opslagfouten blokkeren de regeling niet.
- Geldige meetwaarden, plannerregels en batterijaansturing blijven ongewijzigd.

## 2.0.0-dev.267

- Herstelt uitvoering van geplande standby-opdrachten via de Zendure-moduskoppeling.
- Plannerregels, laadplanning en handmatige overrides blijven ongewijzigd.

## 2.0.0-dev.266

- Nieuwe diagnose- en proefrecords behouden de oorspronkelijke tijdzone-offset voor reproduceerbare historische ID’s.
- Wijzigingsdetectie blijft UTC gebruiken; plannerregels en aansturing blijven gelijk.
- Bestaande archieven blijven behouden. Laat `history_capture_trial_enabled` op `false` staan.

## 2.0.0-dev.265

- Diagnose-download bevat nu de bewaarde snapshotproefobjecten en een exportmanifest.
- Export is begrensd op 16 MiB en 64 objecten; opgeslagen gegevens blijven behouden.
- Laat `history_capture_trial_enabled` op `false` staan bij installatie en download daarna één nieuwe diagnose-ZIP. Een nieuwe opnameproef is niet nodig.

## 2.0.0-dev.264

- Begrensde praktijkproef voor volledige snapshots, standaard uit (`history_capture_trial_enabled: false`).
- Na inschakelen maximaal 30 minuten nieuwe opnamen; begrensde wachtrij en eigen opslag. Opname stopt bij een schrijffout.
- Compacte logregels met looptijd, CPU, geheugen en opgeslagen/gemiste records, ook voor de baseline met opname uit.
- Geen automatische indexverwerking of verwijdering; plannerregels, MEP en batterijaansturing blijven ongewijzigd.
- Start de praktijkproef met 30 minuten opname uit. Inschakelen vereist een appherstart.

## 2.0.0-dev.263

- Nacontrole integreert vermogens over gelijke klokkwartieren en toont apart het afgeleide huisverbruik.
- Volledige kwartierwaarden in de meetarchieven; samenvatting en ongeldige tijdvakken in het dashboard.
- Bronuitval en negatieve energiebalansen blijven ongeldig. Afgeleide waarden zijn geen sluitend bewijs van besparing.
- Geen wijzigingen aan MEP-planning, commitmentregels of batterijaansturing.

## 2.0.0-dev.262

- Nacontrole haalt meetgeschiedenis in begrensde stukken op en daarna alleen nieuwe gegevens; mislukte aanvragen worden opnieuw geprobeerd.
- Ruwe meetreeksen van vandaag en gisteren worden bewaard en meegenomen in de diagnose-download.
- Meetonderbrekingen tonen de sensor en het exacte tijdvak. Ontbrekende waarden blijven ontbrekend.
- Geen wijzigingen aan MEP-planning, commitmentregels of batterijaansturing.

## 2.0.0-dev.261

- Schakelhistorie ververst direct bij klokschakelingen, ook zonder nieuwe planningsrun.
- Een vervallen eigen netlaadsegment blijft NOM in de revisiekandidaat.
- Gele SOC-verwachting wordt vanuit actuele SOC vernieuwd voor het geldende plan; verstreken voorspellingen blijven behouden en planwissels krijgen een markering.
- Paarse SOC-lijn blijft meetgeschiedenis; ontbrekende actuele prognose-invoer wist alleen de toekomst.
- Onbekende confidence verschijnt als — in plaats van 0%.
- Dagdoel, reserve, belastingbescherming en uitvoeringsautoriteit blijven gelden. Dev.254 blijft terugvalbasis.

## 2.0.0-dev.260

- Herplanning vereist Monitor-vrijgave; segmentklok en planbehoud blijven afzonderlijk herleidbaar.
- Bestaand dagplan en vervangers worden vanuit dezelfde actuele snapshot vergeleken; bij gelijke kosten krijgt minder netlaadduur voorrang.
- SOC-bronidentiteit, uitvoeringsgrenzen, dispatchfouten en begrensde selectorfeedback hersteld.
- Tegel 5 verklaart planbehoud en blokkades; diagnostiek bewaart volledige uitvoeringssnapshots en evaluatiebewijs.
- Externe Gielz- en recorderconfiguratie worden niet door deze add-on aangepast; zie docs/development_log/2026-09-14-ha-followup.md.
- Dagdoel, minimumreserve en belastingbescherming blijven gelden. Dev.254 blijft terugvalbasis.

## 2.0.0-dev.259

- Voorkomt afwijzing van behouden marktroutes door een negatieve afrondingsrest; echte ongeldige energietoewijzingen blijven afgewezen.
- Behoudt de laatste werkelijke SOC-historie bij een tijdelijke ophaalfout, met zichtbare verouderingsmelding en ongewijzigd meeteindpunt.
- Begrensde PicoT-sensorattributen voor Home Assistant Recorder; volledige details blijven in dashboard en diagnostiek.
- Planningsregels ongewijzigd. Dev.254 blijft de afgesproken pre-stable terugvalbasis.

## 2.0.0-dev.258

- Houdt aanhoudende extra huisbelasting tijdelijk bij in de prognose voor alle laadkandidaten.
- Beschermt lopend netladen tegen korte onderbrekingen zolang de belasting aanhoudt; vrijgave bij verdwenen belasting, werkelijk 100% SOC of het bestaande blokeinde.
- Kleine SOC-tekorten mogen alleen wachten wanneer tijdig herstel tot werkelijk 100% aantoonbaar haalbaar blijft. Reserve en dagdoel blijven verplicht.
- Diagnose bevat de belastingbescherming. Vaste klokkwartieren blijven behouden; dev.254 blijft pre-stable en terugvalbasis.

Na installatie: observeer langdurige belasting, vrijgave na afloop en werkelijk afvinken van het dagdoel.

## 2.0.0-dev.257

- Zet het verstreken SOC-lijnverloop vast op het tijdstip van een nieuwe prognose. Een gewijzigd start-SOC trekt de historische lijn niet meer mee.
- Begint de nieuwe verwachting afzonderlijk en tekent geen verbinding over een periode zonder prognose.
- Bewaart de lijnsecties en bronverwijzingen na herstart; vergroot de begrensde cache voor de extra snijpunten.
- Alleen SOC-weergave gewijzigd. MEP en aansturing blijven ongewijzigd; dev.254 blijft de vaste pre-stable terugvalbasis.

Na installatie: controleer dev.257 en vergelijk hetzelfde verstreken tijdstip vóór en na een nieuwe prognose.

## 2.0.0-dev.256

- Bewaart verstreken SOC-prognosepunten naast de werkelijke SOC; alleen de toekomstige verwachting wordt vervangen. Prognosehistorie blijft bewaard na herstart.
- Verduidelijkt de legenda: SOC-prognose (historie + actuele verwachting).
- Voorkomt een losse herstelmelding wanneer Home Assistant de voorafgaande storingsmelding niet heeft ontvangen, bijvoorbeeld tijdens een herstart.
- MEP en de klokkwartierproef blijven ongewijzigd. Dev.254 blijft de vaste pre-stable terugvalbasis.

Na installatie: controleer dev.256 en of verstreken prognosepunten bij updates blijven staan.

## 2.0.0-dev.255

- Gebruikt vaste klokkwartieren voor historische huisvraag, zodat alleen een verschoven polltijd de toekomstige verbruiksverwachting niet verandert.
- Rekent gedeeltelijke begin- en eindkwartieren evenredig mee. Dagdoel, reserve, prijsselectie en actuele invoer blijven van kracht.
- Begrensde observatieproef: dev.254 blijft de vaste pre-stable terugvalbasis. Bij slechter gedrag direct terug; maximaal één kleine optimalisatie als het gedrag niet slechter is. Daarna bij onvoldoende resultaat terug en opnieuw ontwerpen.

## 2.0.0-dev.254

- Toont de geplande SOC als doorgetrokken lijn met behoud van de moduskleuren.
- Geeft de werkelijke SOC een vaste paarse kleur, inclusief legenda. Ontbrekende metingen blijven zichtbaar als onderbreking.
- Alleen weergave gewijzigd; SOC-gegevens, planning en aansturing blijven ongewijzigd.

Na installatie: controleer dev.254 en de SOC-lijnen in de prijsgrafiek.

## 2.0.0-dev.253

- Neemt de oorspronkelijke marktroute mee in de ongearceerde planreferentie. De eerste handel geldt niet meer ten onrechte als een latere optimalisatie.
- Herstelt de oorspronkelijke handelssegmenten via hun bewaarde bronverwijzingen, ook na planrevisies en herstart. Latere laadwijzigingen worden niet in de oorspronkelijke referentie overgenomen.
- Alleen latere afwijkingen van het volledige oorspronkelijke plan krijgen arcering. MEP en aansturing blijven ongewijzigd.

Na installatie: controleer dev.253 en of oorspronkelijke handel ongearceerd is.

## 2.0.0-dev.252

- Corrigeert arcering: alleen afwijkende delen ten opzichte van het eerste vastgelegde dagplan worden gearceerd. Ongewijzigde delen blijven zonder arcering, ook bij een nieuwe planrevisie.
- Herstelt de oorspronkelijke referentie uit de bestaande planhistorie na herstart. Ontbrekende referentie wordt expliciet gemeld.
- Toont het kostenverschil bij minder netladen boven de terugbliktabel onder Financieel, met datum en status of de reden waarom nog geen bedrag beschikbaar is.
- MEP, financiële rekenregels en aansturing blijven ongewijzigd.

Na installatie: controleer dev.252, de arcering bij aangepaste plandelen en Financieel > Terugblik netladen.

## 2.0.0-dev.251

- Voegt een passieve dagelijkse terugblik op netladen toe: modelmatig vermijdbare kWh, kostenverschil en afwijking van de vastgelegde PV-verwachting. De berekening behoudt batterij-export, het hoofdlaaddoel en de eindvoorraad; onvolledige meetdagen tellen niet mee in de trend.
- Toont de werkelijke SOC als groene traplijn naast de gestreepte oorspronkelijke prognose in de prijsgrafiek. Ontbrekende metingen blijven zichtbaar als onderbreking.
- Arceert de prijsbalken precies binnen gekozen NOM-, netlaad- en handelssegmenten, inclusief gedeeltelijke kwartieren.
- Bewaart de terugblik over herstarts en voegt de gegevens toe aan de diagnose-download. MEP, evaluatie en aansturing blijven ongewijzigd.

Na installatie: controleer dev.251, de twee SOC-lijnen en arcering. Onder Financieel verschijnt de terugblik; de lopende dag is voorlopig. Dit is een modelschatting met voorkennis en geen automatisch gewijzigd laadbeleid. Browser- en livecontrole volgen na installatie.

## 2.0.0-dev.250

- Beoordeelt vermindering van netladen ook bij een hogere actuele SOC wanneer de gemeten PV niet boven CENTRAL ligt.
- Vermindert uitsluitend via de bestaande planning, met behoud van het laaddoel en controle van de overige hoofdopdrachten.
- Een gewijzigde SOC kan dezelfde PV-metingen opnieuw relevant maken; identieke herhaalde metingen starten geen nieuwe prijszoektocht.

Na installatie: controleer versie dev.250 en of netladen bij voldoende verwachte energie wordt verminderd.

## 2.0.0-dev.249

- Bewaart de oorspronkelijke SOC-prognose bij het plan, zodat de lijn na een herstart terugkomt bij hetzelfde behouden plan.
- Kan voor bestaande installaties de oorspronkelijke prognose eenmalig uit de diagnosehistorie herstellen, uitsluitend bij overeenkomende plan- en energiepadidentiteit.
- Het oorspronkelijke berekenmoment blijft zichtbaar. Een prognose van een ander plan of een verlopen prognose wordt niet overgenomen.

Na installatie: controleer de SOC-lijn en het oorspronkelijke berekenmoment. De planningslogica blijft ongewijzigd.

## 2.0.0-dev.248

- Herstelt de onterechte melding `daily_reference_household_horizon_incomplete` bij handelssegmenten met tijdgrenzen op fracties van seconden.
- De prognosedekking wordt met exacte tijdsduren gecontroleerd. Afrondingsverschillen veroorzaken hierdoor geen onnodige terugval naar NOM; echte gaten blijven afgewezen.

Na installatie: controleer dev.248 en of NOM- en marktvensters over opeenvolgende berekeningen behouden blijven zonder deze foutmelding.

## 2.0.0-dev.247

- Herkent een historisch gemeten SOC van 100% tijdens het toen geldige hoofdlaadvenster, ook als PicoT op dat moment niet draaide. Het bewijs en de oorspronkelijke laadopdracht blijven bewaard.
- Beoordeelt overbodige herstel-laadsegmenten opnieuw via de canonieke planner. Een achterhaald hoofdlaadsegment wordt niet uitgevoerd terwijl die herbeoordeling nog loopt.
- Gebruikt dezelfde tariefgrenzen bij de berekening van handelscapaciteit en exportsimulatie. Dit voorkomt onterechte afwijzing door een verschil tussen gevraagd en berekend exportvolume.
- Spreadvoorwaarden blijven van toepassing; een groot prijsverschil alleen garandeert geen uitvoerbare marktroute.

Na installatie: controleer dev.247, de historische SOC-herkenning en de nieuwe marktberekening. Werking in Home Assistant moet live worden bevestigd.

## 2.0.0-dev.246

- Verhelpt de StopIteration-crash in de marktplanner bij verschoven tijdgrenzen van de huisverbruiksvoorspelling.
- De exportsimulatie wordt gesplitst op de tariefgrenzen, zodat ieder exportdeel een passend tarief krijgt.
- Een ontbrekende prijsmatch wijst de handelskandidaat af met een expliciete reden. Er wordt geen prijs verzonnen of gedeeltelijke kandidaat gepubliceerd.
- Dagelijkse laadopdrachten, handelsvolume en spreadregels blijven behouden.

Na installatie: controleer dev.246 en of de planner zonder crash blijft draaien. Livewerking moet in Home Assistant worden bevestigd.

## 2.0.0-dev.245

- Het behouden laadplan blijft zichtbaar, inclusief het oorspronkelijke NOM-venster en de planidentiteit.
- Bij hetzelfde behouden plan blijft de oorspronkelijke SOC-prognose zichtbaar met het berekenmoment. Na een herstart zonder eerdere prognose blijven de laadvensters zichtbaar; er wordt geen SOC-lijn verzonnen.
- De marktroute kan alle gepubliceerde dagprijzen gebruiken voor haar fictieve laadreferentie, inclusief verstreken kwartieren. Uitvoerbare acties blijven in het resterende tijdvenster.
- Echte gaten in de prijspublicatie blijven de marktvergelijking blokkeren.

De afspraken voor dagelijks laden, optimalisatie en optionele herstelbaarheid blijven ongewijzigd. Na installatie: controleer dev.245, het behouden NOM-venster en de marktroute. Werking in Home Assistant moet live worden bevestigd.

## 2.0.0-dev.244

Ontwikkelrelease voor de gezamenlijke liveproef van de dagelijkse laadcyclus en de user-rule-marktroute.

- Dagelijkse laadopdracht met eigen identiteit en 100%-doel; PV-, hybride en netlaadsegmenten blijven bij dezelfde opdracht horen.
- Aanvullende laadopdrachten behouden hun eigen doel en voltooiing.
- Marktvolume en minimumspread instelbaar in de strategiepagina; maximaal één handelsopdracht per regel per leveringsdag.
- Optionele herstel-/nettowinsttoets, standaard uit. Een lege minimumspread schakelt nieuwe handel uit.
- Bestaande laad- en handelsvensters blijven behouden tijdens optimalisatie en herstart.
- Stopbewaking gebruikt actuele SOC, het handelsvenster, gemeten export en werkelijke modusterugmelding. Meetgaten leveren geen verzonnen volume op.
- Minder herhaalde laadberekeningen. Tijdens marktberekeningen komt de bestaande uitvoeringsbewaking tussentijds aan bod; vóór uitvoering wordt nieuwe input ingelezen.

Na installeren: controleer dev.244 in PicoT en vul de gewenste handelsfractie en minimumspread in. Herstel kan voor de eerste proef uit blijven. Bestaande instellingen en historische diagnostiek blijven bewaard.

Dit is een ontwikkelrelease: lokale controles zijn uitgevoerd; werking met de echte HA-meethistorie en modusfeedback wordt in de gezamenlijke liveproef beoordeeld.
