<div align="center">

<p>
  <img src="logo.png" alt="Razer Control" width="136">
</p>

# Razer Control

**Лёгкая открытая утилита для Razer DeathAdder V3 Pro по прямому USB HID**

Управление 5 ступенями DPI, частотой опроса до 8000 Гц, локальными профилями и 4 живыми темами на Windows 10/11 без установки Razer Synapse, учётных записей и фоновой телеметрии.

<p>
  <a href="https://github.com/Mosticheeek/RazerControl/releases/latest">
    <img src="https://img.shields.io/badge/Скачать-v2.4.0-10D98B?style=for-the-badge&logo=windows&logoColor=06150E" alt="Releases">
  </a>
  <a href="https://mosticheeek.github.io/RazerControl/">
    <img src="https://img.shields.io/badge/Страница_проекта-GitHub_Pages-191C23?style=for-the-badge&logo=googlechrome&logoColor=10D98B" alt="Website">
  </a>
  <a href="CHANGELOG.md">
    <img src="https://img.shields.io/badge/Changelog-v2.4.0-191C23?style=for-the-badge&logo=github&logoColor=F1F5F9" alt="Changelog">
  </a>
</p>

<p>
  <img src="https://img.shields.io/badge/Windows-10_%2F_11_(x64)-0B0C10?style=flat-square&logo=windows11&logoColor=38BDF8" alt="Windows">
  <img src="https://img.shields.io/badge/Python-3.11+-0B0C10?style=flat-square&logo=python&logoColor=FACC15" alt="Python">
  <img src="https://img.shields.io/badge/UI-PySide6-0B0C10?style=flat-square&logo=qt&logoColor=10D98B" alt="PySide6">
  <img src="https://img.shields.io/badge/RAM_в_трее-36.7_МБ-0B0C10?style=flat-square&color=10D98B" alt="RAM">
  <img src="https://img.shields.io/badge/Сеть-0_Мбит%2Fс-0B0C10?style=flat-square" alt="Offline">
</p>

<br>

<img src="screenshots/theme-m3.png" alt="Razer Control v2.4.0 - Material M3" width="880">

</div>

---

## Галерея тем и интерфейса

В приложении доступны 4 фирменные темы оформления с уникальным живым фоном (120 FPS), ручной настройкой акцента и адаптивным OSD-уведомлением в цветах активной темы.

<table>
  <tr>
    <td align="center" width="50%">
      <img src="screenshots/theme-m3.png" alt="Material M3" width="100%"><br>
      <b>Material M3</b><br>
      <sub>Мятный акцент • интерактивная геометрия</sub>
    </td>
    <td align="center" width="50%">
      <img src="screenshots/theme-oled.png" alt="OLED Black" width="100%"><br>
      <b>OLED Black</b><br>
      <sub>Истинный чёрный фон • звёздное небо</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="screenshots/theme-sakura.png" alt="Sakura UI" width="100%"><br>
      <b>Sakura UI</b><br>
      <sub>Тёмно-сливовая палитра • падающие лепестки</sub>
    </td>
    <td align="center" width="50%">
      <img src="screenshots/theme-crimson.png" alt="Crimson Snow" width="100%"><br>
      <b>Crimson Snow</b><br>
      <sub>Светлая бело-кровавая тема • алые осколки</sub>
    </td>
  </tr>
</table>

<details>
  <summary><b>Показать экран настроек, выбора акцентов и Sleep Guard</b></summary>
  <br>
  <p align="center">
    <img src="screenshots/settings.png" alt="Экран настроек Razer Control v2.4.0" width="860">
  </p>
</details>

---

## Потребление ресурсов и сравнение с Razer Synapse

Реальный замер запущенного `RazerControl.exe` в Диспетчере задач Windows 11 x64:

<p align="center">
  <img src="screenshots/task-manager.png" alt="Диспетчер задач Windows 11: RazerControl.exe - 0% ЦП, 36.7 МБ ОЗУ, 0 Мбит/с сети" width="860">
</p>

<table width="100%">
  <thead>
    <tr>
      <th align="left" width="240">Параметр</th>
      <th align="left" width="210">Razer Control v2.4.0</th>
      <th align="left" width="210">Razer Synapse 3 / 4</th>
      <th align="left" width="240">Примечание</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><b>ОЗУ в системе</b></td>
      <td><b>~36.7 МБ</b> (35-50 МБ)</td>
      <td>350-700 МБ</td>
      <td>Замер в Диспетчере задач Windows 11 x64</td>
    </tr>
    <tr>
      <td><b>Нагрузка на ЦП и ГП</b></td>
      <td><b>0%</b> (0.0-0.1% в фоне)</td>
      <td>1-4%</td>
      <td>Анимации полностью ставятся на паузу в трее</td>
    </tr>
    <tr>
      <td><b>Количество процессов</b></td>
      <td><b>1 процесс</b></td>
      <td>5-8 процессов и служб</td>
      <td>Сборка PyInstaller (onedir) без фоновых служб</td>
    </tr>
    <tr>
      <td><b>Сетевая активность</b></td>
      <td><b>0 Мбит/с</b> (нет сетевого кода)</td>
      <td>Облачный аккаунт и телеметрия</td>
      <td>Настройки хранятся локально в AppData</td>
    </tr>
    <tr>
      <td><b>Прошивка (Firmware)</b></td>
      <td><b>Не затрагивается</b></td>
      <td>Поддерживается</td>
      <td>Записываются только ступени DPI и частота опроса</td>
    </tr>
    <tr>
      <td><b>Права администратора</b></td>
      <td><b>Не требуются</b></td>
      <td>Требуются при установке</td>
      <td>Установка в каталог текущего пользователя</td>
    </tr>
  </tbody>
</table>

---

## Что нового в v2.4.0

Подробный список изменений доступен в [CHANGELOG.md](CHANGELOG.md). Главные обновления релиза:

* **Модульная архитектура:** код переписан и разбит на 6 читаемых модулей (`razer_control.py`, `hid_driver.py`, `themes.py`, `ui_widgets.py`, `osd.py`, `assets.py`) с аннотациями типов и полным описанием 90-байтного HID-протокола.
* **Белый список USB PID:** драйвер открывает только DeathAdder V3 Pro и HyperPolling Dongle, полностью игнорируя клавиатуры, гарнитуры и другие устройства Razer.
* **Новая векторная иконка и панель задач:** добавлен `AppUserModelID` и многоразмерный логотип DeathAdder V3 Pro для окна, панели задач, `.exe` и установщика; динамическая иконка трея сохранена.
* **Улучшенная стабильность:** устранены откаты ползунка DPI при быстром перетаскивании, убраны пустые `except: pass`, добавлено локальное логирование и автоматическая остановка таймеров в трее.
* **Чистая сборка установщика:** добавлены `build.ps1` и `setup.iss` для воспроизводимой сборки `RazerControl_Setup_2.4.0.exe` в один процесс.

---

## Возможности

* **Прямой USB HID драйвер (`hid_driver.py`):** чтение заряда батареи и статуса зарядки, переключение частоты опроса (`125 / 500 / 1000 / 2000 / 4000 / 8000 Гц`) и 5 ступеней чувствительности (`100-30 000 DPI`), синхронизация с аппаратной кнопкой DPI на мыши.
* **4 локальных профиля:** *Работа*, *Баланс*, *Шутеры*, *Киберспорт* с мгновенным сохранением текущих параметров в активный пресет.
* **Защита сна мыши (Sleep Guard):** через `GetLastInputInfo` ставит на паузу фоновый опрос при простое ПК (`30 / 45 / 60 сек` или `Выкл`), чтобы беспроводная мышь спокойно уходила в энергосбережение.
* **Системный трей и OSD:** переключение профилей, DPI и частоты прямо из трея, опциональный автозапуск Windows (`HKCU\Software\Microsoft\Windows\CurrentVersion\Run`) и всплывающее окно OSD в стиле выбранной темы.

---

## Поддерживаемые устройства

Приложение создано и протестировано на **Razer DeathAdder V3 Pro**. В `hid_driver.py` действует строгий фильтр по `VID 0x1532` и следующим `PID`:

* `0x00B3` - HyperPolling Wireless Dongle (до 8000 Гц)
* `0x00C3` - DeathAdder V3 Pro (HyperPolling)
* `0x00B7` - DeathAdder V3 Pro (Wireless)
* `0x00B6` - DeathAdder V3 Pro (Wired)
* `0x00C2` - DeathAdder V3 Pro (Wired v2)

Остальная периферия Razer намеренно пропускается, чтобы исключить отправку несовместимых команд.

---

## Структура проекта

```text
RazerControl/
├── razer_control.py      # Главное окно, системный трей, конфиг и точка входа
├── hid_driver.py         # USB HID протокол, белый список PID, поток MouseWorkerThread
├── themes.py             # Палитры 4 тем, пресеты, математика DPI и генератор QSS
├── ui_widgets.py         # Виджеты, 120-FPS таймер SmoothClock, живой фон и слайдеры
├── osd.py                # Тематическое всплывающее уведомление OSD
├── assets.py             # Встроенное фото мыши, векторная иконка окна и иконка трея
├── build.ps1             # Скрипт сборки PyInstaller + Inno Setup
├── setup.iss             # Сценарий установщика Windows (Inno Setup 6)
├── requirements.txt      # Зависимости для запуска
├── requirements-dev.txt  # Зависимости для сборки .exe
├── screenshots/          # Скриншоты тем, настроек и Диспетчера задач
├── index.html            # Интерактивная страница проекта (GitHub Pages)
└── CHANGELOG.md          # История версий и исправлений
```

---

## Установка и сборка

### Вариант 1: Готовый установщик Windows

1. Скачайте `RazerControl_Setup_2.4.0.exe` со страницы **[Releases](https://github.com/Mosticheeek/RazerControl/releases/latest)**.
2. Запустите установщик (права администратора не требуются, установка выполняется в `%LOCALAPPDATA%\Programs\RazerControl`).
3. Перед запуском закройте официальный Razer Synapse, чтобы две утилиты не перебивали друг другу команды по USB HID.

### Вариант 2: Запуск из исходников и самостоятельная сборка

```powershell
git clone https://github.com/Mosticheeek/RazerControl.git
cd RazerControl
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\python.exe razer_control.py
```

Для сборки собственного `RazerControl.exe` и установщика выполните:

```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

> **Windows SmartScreen:** установщик не подписан платным коммерческим сертификатом, поэтому Windows может показать стандартное предупреждение при первом запуске. Вы всегда можете проверить исходный код (`hid_driver.py`, `razer_control.py`) и собрать приложение локально.

---

## Отказ от ответственности (Disclaimer)

**Razer Control** является независимым неофициальным проектом с открытым исходным кодом и никак не связан с Razer Inc., не поддерживается и не одобрен этой компанией. Торговые марки **Razer**, **DeathAdder** и **Razer Synapse** принадлежат их законным правообладателям и упоминаются исключительно для указания совместимости устройства. Программное обеспечение предоставляется «как есть» (AS IS).

---

<div align="center">
  <sub><a href="https://github.com/Mosticheeek">Mosticheeek</a> • Windows 10 / 11 (x64)</sub>
</div>
