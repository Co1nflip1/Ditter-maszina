# Ditter

**Ditter** to eksperymentalna aplikacja desktopowa do kreatywnej obróbki obrazu, oparta na ditheringu, warstwach, maskach i ręcznej kontroli efektów. Program powstaje jako narzędzie w stylu prostego edytora graficznego, ale skupionego na estetyce ditheringu, ograniczonych paletach kolorów i świadomym mieszaniu różnych algorytmów przetwarzania obrazu.

Projekt jest rozwijany w Pythonie z interfejsem graficznym opartym o **PySide6**.

---

## Główna idea programu

Ditter nie ma automatycznie „upiększać” zdjęcia. Celem programu jest danie użytkownikowi kontroli nad tym:

- jaki algorytm zostanie użyty,
- gdzie na obrazie zostanie zastosowany,
- jak mocno będzie widoczny,
- jaką paletą kolorów zostanie ograniczony obraz,
- jak obraz zostanie przygotowany przed ditheringiem,
- jak warstwy i maski zostaną ze sobą połączone.

Program rozwija się w kierunku narzędzia, w którym użytkownik pracuje podobnie jak w edytorze graficznym: na warstwach, maskach, paletach i parametrach.

---

## Aktualne funkcje

### Interfejs graficzny

Program posiada graficzny interfejs użytkownika z ciemnym motywem. Interfejs zawiera podgląd obrazu wejściowego i wynikowego oraz zestaw narzędzi do sterowania przetwarzaniem.

Aktualnie dostępne są między innymi:

- podgląd obrazu wejściowego,
- podgląd obrazu wynikowego,
- zoom i przesuwanie obrazu,
- osobne sekcje narzędzi,
- obsługa startu programu bez załadowanego obrazu,
- ładowanie obrazu przez przycisk `Load Image`,
- ładowanie ostatniego wyniku,
- otwieranie folderu z wynikami.

---

### Warstwy

Program posiada system warstw. Docelowa logika programu zakłada:

- warstwę bazową jako czysty obraz bez efektów,
- dodatkowe warstwy algorytmiczne,
- osobne maski dla warstw,
- możliwość kontrolowania widoczności i przezroczystości warstwy,
- możliwość wyboru algorytmu dla danej warstwy.

Warstwa bazowa powinna być neutralnym obrazem wejściowym po ewentualnym preprocessingu. Efekty ditheringu powinny być dodawane dopiero na kolejnych warstwach.

---

### Mask painting

Jedną z najważniejszych funkcji programu jest ręczne malowanie masek. Użytkownik może zaznaczać obszary obrazu, w których dana warstwa algorytmiczna ma być widoczna.

Maska działa w sposób podobny do masek warstw w programach graficznych:

- czarny oznacza brak widoczności warstwy,
- biały oznacza pełną widoczność warstwy,
- odcienie szarości oznaczają częściowe mieszanie.

W interfejsie maska nie jest pokazywana jako czarna plama na obrazie. Zamiast tego używana jest półprzezroczysta nakładka, dzięki której użytkownik widzi, które obszary zostały zaznaczone.

Dostępne funkcje mask painting:

- malowanie maski pędzlem,
- gumka / usuwanie maski,
- regulacja rozmiaru pędzla,
- regulacja opacity pędzla,
- podgląd maski jako nakładki,
- czyszczenie maski,
- odwracanie maski,
- zapisywanie maski,
- ponowne ładowanie maski.

---

### Algorytmy ditheringu

Program obsługuje algorytmy ditheringu używane do uzyskania charakterystycznego efektu ograniczonej palety i wzorów pikselowych.

Aktualnie używane lub planowane w systemie warstw algorytmy obejmują między innymi:

- Bayer / ordered dithering,
- Floyd–Steinberg,
- dalsze algorytmy planowane w przyszłości.

Dithering może być stosowany na osobnych warstwach i kontrolowany za pomocą masek.

---

### Preprocessing obrazu

Przed zastosowaniem ditheringu obraz może zostać przygotowany przez podstawowe korekcje.

Dostępne parametry preprocessingu:

- jasność,
- kontrast,
- gamma,
- nasycenie.

Preprocessing pozwala przygotować obraz wejściowy przed zastosowaniem algorytmów ditheringu. Dzięki temu użytkownik może wpłynąć na to, jak algorytm zinterpretuje cienie, światła i kolory.

---

### Palety kolorów

Ditter obsługuje palety kolorów, które kontrolują końcowy wygląd obrazu.

Dostępne funkcje:

- wybór gotowej palety,
- wybór liczby kolorów,
- własne palety użytkownika,
- zapis palet do plików JSON,
- podgląd palety jako `palette_preview.png`.

Paleta nie musi być płynnym gradientem. Może być dowolnym zestawem kolorów wybranych przez użytkownika.

---

### Historia wyników

Program zapisuje wyniki w sposób umożliwiający porównywanie różnych ustawień.

Struktura wyników:

```text
outputs/
├── latest/
│   ├── output.png
│   ├── final_soft.png
│   ├── final_quantized.png
│   ├── palette_preview.png
│   └── settings.txt
│
└── runs/
    └── run_YYYY-MM-DD_HH-MM-SS/
        ├── output.png
        ├── final_soft.png
        ├── final_quantized.png
        ├── palette_preview.png
        └── settings.txt
```

Folder `latest` zawiera ostatni wynik, a `runs` przechowuje historię kolejnych uruchomień.

---

### Historia ustawień

Projekt przewiduje lub posiada system historii ustawień, który pozwala zapisywać snapshoty parametrów i wracać do wcześniejszych konfiguracji.

Założenie tej funkcji:

- zapis ustawień po przetworzeniu obrazu,
- ręczne zapisywanie snapshotów,
- przywracanie wybranych ustawień,
- oddzielenie historii ustawień od historii obrazów wynikowych.

---

### Przetwarzanie w tle

Obróbka obrazu może być czasochłonna, dlatego program wykorzystuje przetwarzanie w tle. Dzięki temu interfejs nie powinien zawieszać się podczas kliknięcia `Run Processing`.

Założenia:

- GUI pozostaje responsywne,
- przycisk przetwarzania może być blokowany podczas pracy,
- wynik pojawia się po zakończeniu procesu,
- błędy są pokazywane w statusie programu.

---

## Uruchamianie programu

### Wymagania

Program wymaga Pythona oraz zależności zapisanych w `requirements.txt`.

Najważniejsze biblioteki:

- PySide6,
- Pillow,
- NumPy.

---

### Uruchomienie GUI

W CMD:

```cmd
cd /d C:\Users\Marcin\ditter
.\.venv\Scripts\python.exe gui.py
```

Alternatywnie:

```cmd
cd /d C:\Users\Marcin\ditter
.\.venv\Scripts\activate.bat
python gui.py
```

---

### Uruchomienie trybu CLI

```cmd
cd /d C:\Users\Marcin\ditter
.\.venv\Scripts\python.exe main.py
```

Tryb CLI służy do uruchomienia przetwarzania bez interfejsu graficznego.

---

## Struktura projektu

Przykładowe ważne pliki:

```text
main.py              # główny pipeline przetwarzania
gui.py               # interfejs graficzny
dithering.py         # algorytmy ditheringu
blending.py          # mieszanie obrazów i masek
preprocessing.py     # korekcja obrazu przed ditheringiem
palettes.py          # palety kolorów
palette_editor.py    # edytor własnych palet
image_viewer.py      # podgląd obrazu, zoom i pan
layers.py            # logika warstw
requirements.txt     # zależności projektu
README.md            # opis projektu
```

---

## Pliki, których nie warto wrzucać do repozytorium

Do GitHuba zwykle nie należy wrzucać:

```text
.venv/
__pycache__/
outputs/
masks/backups/
*.pyc
```

Te pliki są lokalne, generowane automatycznie lub robocze.

---

## Planowane funkcje

### 1. Stabilizacja systemu warstw

Najważniejszy kierunek rozwoju to dopracowanie warstw:

- neutralna warstwa bazowa bez efektów,
- warstwy algorytmiczne z własnymi maskami,
- blokada edycji warstwy bazowej,
- lepsza migracja starszych projektów,
- czytelniejsza tabela warstw.

---

### 2. Lepszy edytor palet

Obecny edytor palet powinien zostać przebudowany w kierunku bardziej wizualnego narzędzia.

Planowane funkcje:

- koło barw lub wygodny picker kolorów,
- podgląd aktualnie wybranego koloru,
- przycisk `Apply / Add Color`,
- lista kolorów jako swatche,
- możliwość przesuwania kolorów,
- edycja RGB i HEX jako funkcja pomocnicza,
- zapis własnych palet.

---

### 3. Pasek postępu

Podczas dłuższego przetwarzania program powinien pokazywać postęp.

Plan:

- pasek postępu 0–100%,
- tekst aktualnego etapu,
- komunikaty typu:
  - ładowanie obrazu,
  - preprocessing,
  - generowanie warstw,
  - kompozycja,
  - zapis historii.

---

### 4. Reset ustawień i historia konfiguracji

Planowana lub rozwijana funkcja:

- reset wszystkich ustawień do domyślnych,
- historia snapshotów ustawień,
- możliwość powrotu do wcześniejszych konfiguracji,
- oddzielenie ustawień od plików wynikowych.

---

### 5. Więcej algorytmów ditheringu

W przyszłości można dodać kolejne algorytmy, np.:

- Atkinson,
- Sierra,
- Jarvis–Judice–Ninke,
- Stucki,
- halftone,
- pattern dithering.

Każdy algorytm powinien działać jako osobna warstwa albo narzędzie możliwe do zastosowania przez maskę.

---

### 6. Efekty jako warstwy

Docelowo program może obsługiwać nie tylko dithering, ale też warstwy efektów:

- glitch,
- posterization,
- scanlines,
- CRT look,
- halftone,
- pixel sorting,
- noise,
- color shift.

Efekty powinny być kontrolowane podobnie jak algorytmy: przez warstwy, maski i parametry.

---

### 7. Eksport i presety

Planowane funkcje eksportu:

- zapis presetów ustawień,
- zapis konfiguracji warstw,
- eksport finalnego obrazu,
- eksport wariantów,
- import i eksport własnych palet.

---

## Status projektu

Ditter jest projektem eksperymentalnym i aktywnie rozwijanym. Program jest już funkcjonalnym prototypem, ale wiele elementów wymaga dalszego dopracowania, szczególnie:

- logika warstwy bazowej,
- czytelność interfejsu,
- edytor palet,
- historia ustawień,
- stabilizacja systemu masek,
- organizacja projektu pod dalszy rozwój.

---

## Filozofia projektu

Najważniejsza zasada:

> Program nie ma decydować za użytkownika, co wygląda dobrze. Program ma dać narzędzia, żeby użytkownik mógł świadomie kontrolować efekt.

Ditter ma być narzędziem do eksperymentowania z obrazem, a nie automatycznym filtrem.
