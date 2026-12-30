<div align="center">

# Clase-E Studio

**Diseño, simulación y construcción de amplificadores de RF clase E, desde la elección del MOSFET hasta el bobinado.**

![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-3776AB?logo=python&logoColor=white)
![Licencia: GPL v3](https://img.shields.io/badge/licencia-GPLv3-blue)
![GUI: CustomTkinter](https://img.shields.io/badge/GUI-CustomTkinter-1f6feb)
![Idiomas: inglés y español](https://img.shields.io/badge/UI-English%20%7C%20Espa%C3%B1ol-1a7f37)

[English](README.md) · **Español**

<img src="images/design_es.png" alt="Pestaña Diseño: esquema de la etapa de potencia con valores calculados, esfuerzos y pérdidas" width="900">

</div>

Clase-E Studio es una aplicación de escritorio para radioaficionados y experimentadores de RF. Se ingresan la banda, la tensión de
alimentación y la potencia deseada **en la antena**, y se elige un MOSFET. El programa entrega un diseño completo y construible:
valores de componentes, bobinado de toroides, filtro pasabajos, excitación de compuerta, disipador, formas de onda esperadas y
netlists SPICE. También diseña el modulador de alimentación para un transmisor EER (eliminación y restauración de envolvente).

Va más allá de las ecuaciones clásicas de Sokal. Un solver periódico no lineal reajusta la red con C<sub>oss</sub> dependiente de la
tensión, tiempo de conmutación finito, pérdidas de los componentes, bobinas de espiras enteras y el filtro pasabajos real como carga.

> [!IMPORTANT]
> Los modelos se contrastaron con ngspice, **no con mediciones en hardware**. Cada diseño es un punto de partida: conviene
> encenderlo con tensión reducida, sobre una carga fantasma, y medir.

## Contenido

- [Características](#características)
- [Instalación](#instalación)
- [Primeros pasos](#primeros-pasos)
- [Un ejemplo completo](#un-ejemplo-completo-8-w-en-80-m)
- [Cómo funciona](#cómo-funciona)
- [Exportación a SPICE](#exportación-a-spice)
- [Base de MOSFETs](#base-de-mosfets)
- [Limitaciones](#limitaciones)
- [Pruebas](#pruebas)
- [Estructura del proyecto](#estructura-del-proyecto)
- [Agregar un idioma](#agregar-un-idioma)
- [Documentación](#documentación)
- [Licencia y créditos](#licencia-y-créditos)

## Características

- **Etapa de potencia completa.** C1, C2, L2, red de adaptación, choque de RF o L1 finita, y filtro pasabajos Chebyshev de 5 o 7
  polos.
- **Valores construibles.** Toroide, espiras, calibre y largo de alambre de cada bobina; alternativa con núcleo de aire; tensión de
  los capacitores; y equivalentes E24.
- **Pérdidas realistas.** Conducción, conmutación, compuerta lenta, diodo de cuerpo, bobinas, capacitores y C<sub>oss</sub>, cada una
  por separado.
- **Verificación de robustez.** Sensibilidad a ±5 % por componente, tolerancias combinadas, respuesta en la banda, ROE 2:1 y 3:1, y
  detección de diseños inestables (duplicación de período).
- **Advertencias útiles.** Cada una trae una recomendación calculada para ese diseño. **Probar soluciones** repite el diseño con cada
  cambio propuesto y marca cuáles funcionan.
- **Guía para elegir el MOSFET.** 38 transistores, con rango de frecuencias útil, tensión máxima y potencia máxima que se actualizan
  al escribir.
- **Modulador EER.** Etapa buck síncrona, filtro de envolvente, alineación de retardos y linealidad con la tensión de alimentación,
  para SSB, AM y modos digitales.
- **Excitación y diseño térmico.** Elección del driver, resistencia total de compuerta, potencia del driver y resistencia térmica del
  disipador.
- **Exportación.** Informe HTML autónomo con esquemas vectoriales, informe de texto y hasta tres netlists para ngspice.
- **Interfaz cómoda.** Español e inglés, intercambiables en caliente; escala de 80 a 300 %; botones de banda; y ayuda en cada campo.

## Instalación

Hace falta Python 3.8 o posterior con Tkinter, más [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter). No se necesita
NumPy: todo el cálculo es Python puro.

```bash
git clone https://github.com/hiperiondev/Amplifier_Class_E_Studio.git
cd Amplifier_Class_E_Studio
python3 -m pip install customtkinter
```

| Si tiene… | Ejecute además |
|---|---|
| Python 3.8 a 3.10 | `python3 -m pip install tomli` |
| Debian o Ubuntu | `sudo apt install python3-tk` |

La carga de la tipografía está implementada para Linux, Windows y macOS, y no instala nada en el sistema. La interfaz se probó en
Linux.

## Primeros pasos

```bash
python3 Amplifier_Class_E_Studio.py
```

1. El programa arranca en español. El idioma se cambia con **Idioma**, en la barra superior.
2. Abra **Configuración** y presione el botón de una banda, o escriba la frecuencia.
3. Cargue la Vdd máxima, la potencia en antena y el MOSFET. Las líneas de color debajo de los campos indican si la combinación es
   razonable.
4. Presione **Calcular**, o Enter en cualquier campo de texto. Un diseño típico tarda de 3 a 6 segundos; los difíciles pueden llegar
   a 30.
5. Lea las advertencias al final de **Diseño**, ajuste y repita.
6. Use **Guardar informe** y **Exportar SPICE** cuando el resultado lo conforme.

<img src="images/config_es.png" alt="Pestaña Configuración con botones de banda y campos de la etapa, los componentes y el modulador EER" width="900">

Al pasar el mouse sobre cualquier **?** se ve para qué sirve el campo y qué valores son habituales:

<img src="images/help_es.png" alt="Ventana de ayuda del campo QL" width="800">

## Un ejemplo completo: 8 W en 80 m

Todas las capturas de esta página son del mismo diseño. Para reproducirlo, presione **80 m**, cargue `8` en la potencia en antena y
`T106-2` en el toroide, y deje el resto como viene (13,8 V, IRF510, QL = 5).

| Resultado | Valor |
|---|---|
| Rendimiento de drenador | 80,1 % (78,8 % con la excitación) |
| Corriente de alimentación | 0,72 A |
| Vds pico | 49 V, para un MOSFET de 100 V |
| Vds pico con ROE 3:1, peor fase | 60 V |
| Segunda armónica en la antena | −68 dBc, simulada |
| Disipador | ≤ 13,7 °C/W |

El programa da una sola advertencia: el IRF510 necesita ese disipador.

También conviene mirar la tabla de la banda. Con componentes fijos, el mismo amplificador da 11,7 W en 3,5 MHz y 3,8 W en 4 MHz, y
en el extremo inferior pierde la conmutación con tensión cero. La clase E es de banda angosta: diseñe para el segmento que realmente
usa.

### Formas de onda

La tensión de drenador vuelve a cero, con pendiente cero, justo antes de que el MOSFET cierre. Por eso las pérdidas de conmutación son
tan bajas.

<img src="images/waveforms_es.png" alt="Tensión de drenador y corriente del MOSFET simuladas durante un período" width="900">

### Componentes y bobinados

<img src="images/components_es.png" alt="Pestaña Componentes: bobinados, capacitores y sus tensiones" width="900">

### Filtro pasabajos

<img src="images/lpf_es.png" alt="Pestaña Filtro LPF: filtro de 7 polos con bobinados y rechazo de armónicos" width="900">

### Modulador EER

<img src="images/eer_es.png" alt="Pestaña EER: modulador buck, filtro de envolvente y etapa de potencia" width="900">

### Construcción y puesta en marcha

<img src="images/build_es.png" alt="Pestaña Construcción: driver, desacoplo, disipador, punta de prueba y carga fantasma" width="900">

### Informe HTML

El informe es un solo archivo que se abre en cualquier navegador y se imprime bien.

<img src="images/report_es.png" alt="Primera página del informe HTML" width="700">

## Cómo funciona

1. **Semilla.** Las ecuaciones de Sokal (QEX, 2001) dan los valores iniciales de R, C1, C2 y L2.
2. **Solver periódico lineal.** Una solución por exponencial de matriz los ajusta para conmutación con tensión cero (ZVS), derivada
   cero (ZdVS) y potencia de salida.
3. **Solver periódico no lineal.** Se reajustan el C1 externo, C2 y el capacitor de adaptación con bobinas de espiras enteras,
   C<sub>oss</sub>(v), tiempo de caída de la corriente, diodo de cuerpo, pérdidas de los componentes y el filtro real como carga.
4. **Compuerta real.** Los mismos componentes se simulan con driver, resistencia de compuerta, C<sub>gd</sub>(v) y canal. De ahí salen
   la disipación del MOSFET, la potencia del driver y la salida con tensión de alimentación baja.

El filtro presenta 50 Ω solo en la frecuencia de trabajo. En los armónicos es reactivo y altera el ZVS, así que cambiar la cantidad
de polos cambia también C1, C2 y el capacitor de adaptación.

### Campos principales

<details>
<summary>Para qué sirven los campos menos evidentes</summary>

| Campo | Uso |
|---|---|
| Potencia en antena / PEP | Potencia después del filtro pasabajos |
| QL | Q con carga de L2-C2. Más alto filtra mejor los armónicos, pero aumenta las pérdidas y angosta la banda |
| f mín, f máx | Banda de la tabla de respuesta. `0` equivale a ±1 % |
| tf 90–10 % medido | Tiempo de caída medido con su driver. Con `0` el programa lo estima |
| Excitación de compuerta | Nivel alto de la onda cuadrada. No puede superar el VGS máximo del MOSFET |
| Alimentación (L1) | `Auto` usa un choque de RF, o L1 finita si C<sub>oss</sub> no entra en C1. `RFC` usa siempre un choque |
| Q sin carga | Pérdidas de bobinas y capacitores. En Lm y en el filtro, `0` copia el Q de L2 |
| Q de Coss del FET | Pérdida en la capacidad de salida del MOSFET; 200 si no se cambia |
| Capacidad de montaje | Capacidad de aleta, pista y driver, en pF. Se descuenta del C1 a montar |
| Inductancia de terminales | Se usa solo en el netlist SPICE |
| ωL1/R de la RFC | Reactancia relativa del choque. `0` equivale a 50 |
| Interfaz térmica | `Mica` (1,6 °C/W), `Direct` (0,5 °C/W) o `Manual` |
| EER: Q2 y Q3 | MOSFET del modulador. `Auto` elige los de menor pérdida |

</details>

## Exportación a SPICE

**Exportar SPICE** guarda hasta tres netlists, escritos para ngspice:

| Archivo por defecto | Contenido |
|---|---|
| `clase_e.cir` | Etapa con el filtro pasabajos; corresponde al informe |
| `clase_e_RL.cir` | Etapa directa sobre la resistencia de carga, para comparar con una medición sin filtro |
| `clase_e_VDMOS.cir` | Etapa con el filtro y un transistor VDMOS con driver en lugar del interruptor ideal (28 de los 38 MOSFETs) |

```bash
ngspice -b clase_e.cir
```

Resultados del ejemplo de 80 m, con los netlists exportados sin modificar:

| | Potencia en antena | Vds pico | Vds al cerrar |
|---|---|---|---|
| Clase-E Studio, interruptor ideal | 8,00 W | 48,8 V | 0,00 V |
| ngspice, `clase_e.cir` | 8,01 W | 48,8 V | 0,01 V |
| Clase-E Studio, compuerta real | 7,97 W | 49 V | 0,8 V |
| ngspice, `clase_e_VDMOS.cir` | 7,88 W | 48,6 V | 0,81 V |

Es un solo diseño. El acuerdo empeora cuando domina C<sub>oss</sub> y Vds pico pasa de unas 5 veces Vdd.

## Base de MOSFETs

Los transistores están en [`mosfets.toml`](mosfets.toml), no en el código. El archivo incluye también 6 MOSFET para el modulador y 4
drivers de compuerta.

<details>
<summary>Los 38 MOSFETs y sus límites prácticos</summary>

Un solo dispositivo, excitación de 10 V (o el máximo del FET), sin contar C<sub>oss</sub>. El límite por C<sub>oss</sub> depende de Vdd
y de la potencia, y el programa lo calcula en cada diseño. La columna de Vdd supone C<sub>oss</sub> despreciable; en la práctica
puede ser menor.

| MOSFET | Vdss (V) | Vdd ≤ (V) | f máx (MHz) | Limita |
|---|---:|---:|---:|---|
| RD15HVF1 | 30 | 6,7 | 33 | pulso mínimo del driver |
| RD16HHF1 | 50 | 11 | 33 | pulso mínimo del driver |
| RD06HVF1 | 50 | 11 | 33 | pulso mínimo del driver |
| IRFZ44N | 55 | 12 | 3,8 | calentamiento del driver |
| IRFZ24N | 55 | 12 | 7,6 | carga de compuerta |
| IRF3205 | 55 | 12 | 1,8 | calentamiento del driver |
| BS170 | 60 | 13 | 33 | pulso mínimo del driver |
| 2N7000 | 60 | 13 | 33 | pulso mínimo del driver |
| 2SK2231 | 60 | 13 | 13 | carga de compuerta |
| VN66AF | 60 | 13 | 33 | pulso mínimo del driver |
| IRF510 | 100 | 22 | 13 | carga de compuerta |
| IRF520 | 100 | 22 | 14 | carga de compuerta |
| IRF530 | 100 | 22 | 9,2 | carga de compuerta |
| IRF540 | 100 | 22 | 3,2 | calentamiento del driver |
| FQP13N10 | 100 | 22 | 12 | carga de compuerta |
| IRF520N | 100 | 22 | 5,8 | carga de compuerta |
| IRF530N | 100 | 22 | 5,8 | calentamiento del driver |
| IRF540N | 100 | 22 | 3 | calentamiento del driver |
| BLF574 | 110 | 25 | 22 | calentamiento del driver |
| MRF101AN | 133 | 30 | 33 | pulso mínimo del driver |
| IRFP250 | 200 | 45 | 2,6 | carga de compuerta |
| IRF630 | 200 | 45 | 7,4 | carga de compuerta |
| IRF640 | 200 | 45 | 4,2 | carga de compuerta |
| IRF610 | 200 | 45 | 15 | carga de compuerta |
| IRF620 | 200 | 45 | 22 | carga de compuerta |
| IRF630N | 200 | 45 | 5,3 | carga de compuerta |
| IRF640N | 200 | 45 | 3,8 | carga de compuerta |
| IRFP240 | 200 | 45 | 3,8 | carga de compuerta |
| IRFP250N | 200 | 45 | 2,4 | calentamiento del driver |
| IRFP260N | 200 | 45 | 1,2 | calentamiento del driver |
| IRF720 | 400 | 90 | 8,2 | carga de compuerta |
| IRF730 | 400 | 90 | 10 | calentamiento del driver |
| IRF740 | 400 | 90 | 3,1 | carga de compuerta |
| IXFN55N50 | 500 | 112 | 0,85 | calentamiento del driver |
| IRF820 | 500 | 112 | 4,2 | carga de compuerta |
| IRF830 | 500 | 112 | 9,7 | calentamiento del driver |
| IRF840 | 500 | 112 | 5 | calentamiento del driver |
| IRFP460 | 500 | 112 | 1,5 | calentamiento del driver |

</details>

### Agregar MOSFETs

Copie un bloque `[mosfet.NOMBRE]` existente, cambie el nombre y complete los valores de la hoja de datos. Las unidades están en el
encabezado del archivo.

- `vdss_v`, `id_a` y `coss_pf` son obligatorios. Sin `rds_on_ohm` el dispositivo se carga, pero no se puede elegir.
- Si falta `qg_nc`, `tf_ns`, `rthjc_c_w` o (sin disipador) `rthja_c_w`, el programa lo **estima** y lo avisa en el diseño. Para un
  resultado confiable, tome esos valores de la hoja de datos.
- `coss_points` admite tres o más pares `[Vds, Coss]` leídos de la curva de la hoja. Mejora el cálculo de Vds pico.
- `tab` indica a qué terminal va unida la aleta: `drain` (si falta) o `source`.
- Un campo desconocido o un valor inválido detiene el programa al arrancar e indica el MOSFET y el campo.

## Limitaciones

- **Todavía sin validación en hardware.** Las mediciones de montajes reales son muy bienvenidas.
- Todos los MOSFETs incluidos traen la curva de C<sub>oss</sub>, pero la mayoría termina en 50 V. Sobre el último punto la curva se
  extrapola, y el informe da el rango de Vds pico resultante.
- No se modela la avalancha. Un diseño con Vds pico mayor que Vdss se marca como no válido.
- El Q de bobinas y capacitores es constante, y la pérdida de los choques de ferrita usa datos de señal débil.
- Los armónicos simulados no incluyen radiación ni acoplamientos del montaje.
- Los botones de banda siguen el plan de bandas de Argentina. Ningún MOSFET de la base pasa de 33 MHz: desde 6 m el programa carga la
  banda, pero avisa que está fuera de rango.
- Los límites de armónicos se basan en normas de la FCC y la UIT. Consulte la reglamentación de su país.

## Pruebas

```bash
python3 -m pip install pytest
python3 -m pytest tests -q
```

No hace falta pantalla. Las pruebas que comparan el solver con ngspice se omiten si `ngspice` no está instalado; conviene tenerlo. El
conjunto completo exige mucho cálculo y puede tardar bastante más de diez minutos.

## Estructura del proyecto

| Ruta | Contenido |
|---|---|
| `Amplifier_Class_E_Studio.py` | Aplicación principal: diseño, informes, netlists e interfaz |
| `nlsolver.py` | Simulación periódica no lineal de la etapa |
| `schematics.py` | Esquemas para la pantalla y en SVG |
| `mosfets.py`, `mosfets.toml` | Base de transistores y drivers, con validación |
| `help_icon.py` | Ayuda de los campos |
| `font_loader.py`, `fonts/` | Tipografía Orbitron, cargada solo para este proceso |
| `i18n.py`, `translations/` | Idiomas de la interfaz |
| `tests/` | Pruebas |
| `docs/`, `images/` | Referencia técnica y capturas de pantalla |

## Agregar un idioma

1. Copie `translations/en.json` a un archivo nuevo, por ejemplo `translations/pt.json`.
2. Traduzca los valores sin tocar las claves.
3. Agregue el idioma a `LANGUAGES` en `i18n.py`, por ejemplo `"pt": "Português"`.

Con eso aparece en el menú de idiomas.

## Documentación

- [Referencia técnica](docs/REFERENCIA_TECNICA.md): modelos, criterios, advertencias y validación en detalle
- [Registro de cambios](CHANGELOG.md)
- [Estado de las correcciones y puntos abiertos](ESTADO_CORRECCIONES.md)

## Licencia y créditos

- Código: [GNU GPL v3](LICENSE).
- Tipografía Orbitron: [SIL Open Font License 1.1](fonts/OFL.txt).
- Basado en [CLASS-E_DESIGN_CALCULATOR](https://github.com/hiperiondev/CLASS-E_DESIGN_CALCULATOR) y en los trabajos sobre clase E de
  Nathan O. Sokal y Frederick H. Raab.
