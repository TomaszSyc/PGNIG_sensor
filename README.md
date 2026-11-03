# PGNiG eBOK Sensor

Integracja Home Assistant do pobierania informacji o saldzie, fakturach, odczytach licznika i zużyciu gazu z serwisu PGNiG / ORLEN mBOK (myorlen.pl).

## Funkcje

- **Integracja Home Assistant** - automatyczne tworzenie sensorów dla salda, faktur, kwot do zapłaty, odczytów licznika, zużycia i ceny gazu.
- **Logowanie jak aplikacja mobilna** - kod SMS jest wymagany tylko przy pierwszej konfiguracji. Później sesja odnawia się automatycznie, bez kolejnych SMS-ów.
- **Wiele punktów poboru** - obsługa wielu punktów poboru gazu (PPG) na jednym koncie; sensory licznika, zużycia i ceny tworzone są osobno dla każdego punktu.
- **Tylko faktury za gaz** - korekty, noty odsetkowe i produkty dodatkowe (np. ubezpieczenia) są pomijane w sensorach faktur.
- **Przycisk odświeżania** - ręczne wymuszenie pobrania danych.

## Wymagania

- Aktywne konto w serwisie https://ebok.myorlen.pl (dawniej eBOK PGNiG) z numerem telefonu do kodów SMS.
- Home Assistant 2025.11 lub nowszy.

## Sensory

Integracja tworzy jedno urządzenie **PGNiG eBOK** dla konta, z następującymi encjami:

| Sensor | Opis | Wartość |
|--------|------|---------|
| `sensor.pgnig_ebok_saldo` | **Saldo** - bieżące saldo konta. | PLN |
| `sensor.pgnig_ebok_do_zaplaty` | **Do zapłaty** - suma wszystkich nieopłaconych faktur za gaz. W atrybutach liczba nieopłaconych faktur, najbliższy termin i kwota płatności, liczba faktur po terminie. | PLN |
| `sensor.pgnig_ebok_ostatnia_wplata` | **Ostatnia wpłata** - kwota ostatniej wpłaty na konto (jak w zakładce Płatności > Pokaż wpłaty w eBOK, bez przeksięgowań i zwrotów nadpłaty). W atrybutach data i typ wpłaty. | PLN |
| `sensor.pgnig_ebok_aktualna_faktura` | **Aktualna faktura** - kwota najnowszej faktury za gaz. W atrybutach numer, daty wystawienia i płatności, status, rodzaj. | PLN |
| `sensor.pgnig_ebok_najblizsza_prognozowana_faktura` | **Najbliższa Prognozowana Faktura** - kwota pozostała do zapłaty dla najbliższej nieopłaconej faktury (prognozy). W atrybutach numer i termin płatności. | PLN |
| `sensor.pgnig_ebok_aktywne_umowy` | **Aktywne Umowy** - liczba umów. W atrybutach lista punktów poboru gazu i umowy bez e-faktury. | liczba |

Dodatkowo dla każdego punktu poboru gazu (`<ppg>` - numer PPG):

| Sensor | Opis | Wartość |
|--------|------|---------|
| `sensor.pgnig_ebok_odczyt_licznika_<ppg>` | **Odczyt Licznika** - najnowszy odczyt licznika gazu. W atrybutach data i status odczytu, zużycie od poprzedniego odczytu. | m³ |
| `sensor.pgnig_ebok_zuzycie_za_okres_<ppg>` | **Zużycie za okres** - zużycie gazu za ostatni okres rozliczeniowy (z faktury). W atrybutach okres, numer faktury, zużycie w m³. | kWh |
| `sensor.pgnig_ebok_cena_gazu_<ppg>` | **Cena gazu** - średni koszt brutto 1 m³ gazu z ostatniej faktury (paliwo + dystrybucja + opłaty stałe). W atrybutach cena za kWh, kwota brutto, zużycie. Może służyć jako cena gazu w panelu **Energia**. | PLN/m³ |

Oraz przycisk:

| Encja | Opis |
|-------|------|
| `button.pgnig_ebok_odswiez_dane` | **Odśwież dane** - natychmiastowe pobranie aktualnych danych. |

> Identyfikatory encji mogą się nieznacznie różnić w zależności od wersji Home Assistant. Faktyczne nazwy znajdziesz w: **Ustawienia** > **Urządzenia i usługi** > **PGNiG eBOK Sensor**.

Koordynator aktualizuje dane co godzinę. W przypadku błędu (np. przerwy technicznej serwisu) próba zostanie ponowiona przy kolejnej aktualizacji.

## Instalacja

### Opcja 1: HACS (Zalecana)

Kliknij poniższy przycisk, aby automatycznie dodać repozytorium do HACS:

[![Otwórz w HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=procaktomasz&repository=PGNIG_sensor&category=integration)

Lub ręcznie:

1. Otwórz HACS w Home Assistant.
2. Kliknij trzy kropki w prawym górnym rogu.
3. Wybierz **Custom repositories**.
4. W polu URL wpisz: `https://github.com/procaktomasz/PGNIG_sensor`
5. W polu Category wybierz: **Integration**.
6. Kliknij Add, a następnie wyszukaj "PGNiG eBOK Sensor" i zainstaluj komponent.
7. Zrestartuj Home Assistant.

### Opcja 2: Instalacja manualna

1. Skopiuj folder `custom_components/pgnig_sensor` do folderu `config/custom_components/` w konfiguracji HA.
2. Zrestartuj Home Assistant.

## Konfiguracja

1. Przejdź do: **Ustawienia** > **Urządzenia i usługi** > **Dodaj integrację**.
2. Wyszukaj **PGNiG eBOK Sensor**.
3. Podaj e-mail i hasło do serwisu myORLEN (eBOK).
4. Na telefon powiązany z kontem zostanie wysłany kod SMS - wpisz go w kolejnym kroku.

Po pierwszym logowaniu integracja odnawia sesję samodzielnie. Jeśli sesja wygaśnie całkowicie, Home Assistant wyświetli powiadomienie o konieczności ponownego uwierzytelnienia - wystarczy podać hasło i nowy kod SMS. Dane logowania można też zmienić w dowolnym momencie opcją **Skonfiguruj ponownie**.

## Historia faktur w statystykach

Integracja może zapisywać faktury za gaz w długoterminowych statystykach Home Assistanta, dzięki czemu kwoty i zużycie z faktur widać w miesiącach wstecz, także na kartach `statistics-graph`.

Włączenie: **Ustawienia** > **Urządzenia i usługi** > **PGNiG eBOK** > **Konfiguruj** i przełącznik **Historia faktur w statystykach**. Wyłączenie przełącznika zatrzymuje dalsze zapisy, ale nie kasuje historii, która już powstała.

Powstają dwie statystyki (`<skrót>` to krótki, stały identyfikator Twojego konta):

- `pgnig_sensor:ebok_<skrót>_invoiced_amount` - kwota brutto faktur w miesiącu,
- `pgnig_sensor:ebok_<skrót>_invoiced_gas` - zużycie gazu z faktur w m³.

Swój skrót znajdziesz w **Narzędzia deweloperskie** > **Statystyki**, szukając „PGNiG eBOK invoiced”.

Do którego miesiąca trafia faktura:

- faktura liczy się w całości w tym miesiącu, w którym wypada najwięcej dni jej okresu rozliczeniowego; przy remisie wygrywa miesiąc późniejszy,
- korekty, noty uznaniowe i odsetkowe oraz faktury bez okresu liczą się w miesiącu przed wystawieniem,
- produkty dodatkowe są pomijane.

Uwaga o prognozach: każda faktura liczy się tak, jak ją wystawiono. Na koncie z prognozami miesiące pokażą prognozy i rozliczenie osobno. Suma za rok jest poprawna, ale pojedynczy miesiąc może odbiegać od faktycznego zużycia.

eBOK zwraca 50 najnowszych faktur. Starsze, które wypadły z tej listy, zostają w historii.

Przykład karty (skrót `0a1b2c3d` jest wymyślony, wstaw własny):

```yaml
type: statistics-graph
title: Koszt gazu z faktur
period: month
chart_type: bar
stat_types: [change]
entities:
  - pgnig_sensor:ebok_0a1b2c3d_invoiced_amount
```

## Rozwiązywanie problemów

- **Nieprawidłowy e-mail lub hasło** - sprawdź, czy możesz zalogować się ręcznie na https://ebok.myorlen.pl.
- **Nie można połączyć się z serwerem** - serwis może mieć przerwę techniczną; spróbuj ponownie później.
- **Nie przychodzi kod SMS** - sprawdź numer telefonu przypisany do konta w serwisie myORLEN.
- Zmiany po stronie serwisu PGNiG / ORLEN mogą powodować tymczasowy brak danych w sensorach.
- Aby włączyć szczegółowe logowanie dla integracji, dodaj w `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.pgnig_sensor: debug
```

Logi nie zawierają haseł ani tokenów sesji, ale przed udostępnieniem ich w zgłoszeniu sprawdź, czy nie ma w nich danych osobowych (np. numerów PPG).

## Nota prawna

Projekt licencjonowany na zasadach MIT. Jest to projekt prywatny, niepowiązany, niesponsorowany ani niewspierany przez ORLEN S.A. ani PGNiG Obrót Detaliczny Sp. z o.o. Nazwy i znaki towarowe należą do ich właścicieli i służą wyłącznie do celów identyfikacyjnych.
Źródłem danych dla integracji są serwisy https://ebok.myorlen.pl/ oraz https://mbok.myorlen.pl/.
