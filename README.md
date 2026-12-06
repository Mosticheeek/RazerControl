<div align="center">

# Razer Control

**Лёгкая, быстрая и красивая альтернатива Razer Synapse для Razer DeathAdder V3 Pro**

Управление DPI, частотой опроса до 8000 Гц, профилями и темами оформления без фонового мусора и телеметрии.

<p>
  <a href="https://github.com/Mosticheeek/RazerControl/releases/latest">
    <img src="https://img.shields.io/badge/Скачать_установщик-v2.3.0_(29.6_МБ)-10D98B?style=for-the-badge&logo=windows&logoColor=06150E" alt="Download v2.3.0">
  </a>
  <a href="https://mosticheeek.github.io/RazerControl/">
    <img src="https://img.shields.io/badge/Страница_проекта-GitHub_Pages-191C23?style=for-the-badge&logo=googlechrome&logoColor=10D98B" alt="Website">
  </a>
</p>

<p>
  <img src="https://img.shields.io/badge/Windows-10_%2F_11_(x64)-0B0C10?style=flat-square&logo=windows11&logoColor=38BDF8" alt="Windows">
  <img src="https://img.shields.io/badge/Python-3.11+-0B0C10?style=flat-square&logo=python&logoColor=FACC15" alt="Python">
  <img src="https://img.shields.io/badge/UI-PySide6_120_FPS-0B0C10?style=flat-square&logo=qt&logoColor=10D98B" alt="PySide6">
  <img src="https://img.shields.io/badge/RAM_в_трее-~35_МБ-0B0C10?style=flat-square" alt="RAM">
</p>

</div>

---

## Зачем нужен Razer Control

Официальный Razer Synapse держит в фоне 5–8 процессов и потребляет до 700 МБ оперативной памяти. **Razer Control** общается с мышью напрямую по USB HID, живёт в системном трее в одном процессе и запускается меньше чем за полсекунды.

| Параметр | Razer Control v2.3.0 | Razer Synapse 3 / 4 |
| :--- | :--- | :--- |
| **ОЗУ в трее (фон)** | **32 – 48 МБ** | 350 – 700 МБ |
| **Нагрузка на ЦП в трее** | **0.0 – 0.05%** | 1 – 4% |
| **Количество процессов** | **1 процесс** | 5 – 8 процессов и служб |
| **Размер установщика** | **29.6 МБ** | 500+ МБ |
| **Время запуска** | **~0.4 сек** | 5 – 15 сек |
| **Аккаунт / телеметрия** | **Нет** | Требуется |

---

## Возможности

* **Прямое управление по USB HID** — поддержка проводного режима, беспроводного донгла и **HyperPolling Wireless Dongle (до 8000 Гц)**.
* **5 ступеней чувствительности (100 – 30 000 DPI)** — плавные ползунки на 120 FPS, точный ручной ввод и синхронизация с аппаратной кнопкой DPI на мыши.
* **Частота опроса (HyperPolling)** — переключение в один клик: `125 / 500 / 1000 / 2000 / 4000 / 8000 Гц`.
* **4 готовых пресета** — *Работа*, *Баланс*, *Шутеры*, *Киберспорт* с возможностью перезаписать любой профиль под себя.
* **4 темы оформления с живым фоном и автоматическим акцентом**:
  * **Material M3** — тёмная тема с мятным акцентом и интерактивной паутиной
  * **OLED Black** — чисто чёрный `#000000` фон с небесным акцентом и звёздным космосом
  * **Sakura UI** — тёмно-сливовая палитра с падающими лепестками сакуры
  * **Crimson Snow** — белоснежный фон с глубоким кроваво-красным акцентом и осколками
* **Уведомления OSD в стиле Razer Synapse** — всплывающая плашка в углу экрана, которая автоматически подстраивается под выбранную тему и цвет акцента.
* **Защита сна мыши (Sleep Guard)** — автоматически ставит на паузу фоновый USB-опрос при простое ПК, чтобы беспроводная мышь без проблем уходила в сон.
* **Системный трей и автозапуск** — быстрое переключение профилей, DPI и частоты опроса прямо из меню трея.

---

## Установка (1 файл, ничего лишнего)

Никакой Python или дополнительные библиотеки не требуются — всё уже вшито в установщик.

1. Перейдите в раздел **[Releases](https://github.com/Mosticheeek/RazerControl/releases/latest)** и скачайте **`RazerControl_Setup_2.3.0.exe`**.
2. Запустите установщик (права администратора не требуются — установка идёт в папку текущего пользователя).
3. При желании отметьте создание ярлыка на рабочем столе и автозапуск вместе с Windows.

> **Важно про Windows SmartScreen:** установщик не подписан платным коммерческим сертификатом, поэтому при первом запуске Windows может показать предупреждение *«Система Windows защитила ваш компьютер»*. Нажмите **Подробнее → Выполнить в любом случае**. Полный исходный код программы открыт в файле `razer_control.py`.

> **Совет:** закройте или удалите официальный Razer Synapse перед использованием, чтобы две программы не перебивали друг другу настройки по USB.

---

## Поддерживаемые устройства

* **Razer DeathAdder V3 Pro** (Wired / Wireless / HyperPolling Dongle 8000 Гц)
* *Другие современные мыши Razer на том же протоколе HID (`VID 0x1532`) также могут работать корректно.*

---

## Сборка из исходников

```powershell
git clone https://github.com/Mosticheeek/RazerControl.git
cd RazerControl
python -m venv .venv
.\.venv\Scripts\pip.exe install PySide6 hidapi pyinstaller
.\.venv\Scripts\python.exe razer_control.py
```

---

<div align="center">
  <sub>Сделано <a href="https://github.com/Mosticheeek">Mosticheeek</a> • Windows 10 / 11 (x64)</sub>
</div>
