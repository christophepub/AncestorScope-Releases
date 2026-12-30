# AncestorScope · Primeros pasos

[Français](GUIDE.md) · [English](GUIDE.en.md) · [Deutsch](GUIDE.de.md) · **Español** · [Português](GUIDE.pt.md)

[README en español](README.es.md)

## Primera visita

1. **En línea** · Abre [AncestorScope](https://ancestorscope.com/). Elige **Probar con un árbol ficticio** o **Abrir mi archivo GEDCOM**. El archivo se queda en tu dispositivo. No necesitas instalar nada ni crear una cuenta.
2. **Sin conexión en Mac o Windows** · Descarga [AncestorScope-local.html](https://github.com/christophepub/AncestorScope-Releases/releases/download/pilote-hors-ligne-6/AncestorScope-local.html) y haz doble clic en el archivo para abrirlo en el navegador.

También hay un [Modo avanzado con Python](#modo-avanzado-con-python).

## Manejar la rueda

Haz clic en un nombre para abrir su ficha. Desde ahí puedes ir al padre, a la madre o a un hijo. Usa la rueda del ratón para ampliar y arrastra para desplazar la vista. **Volver a centrar la vista** recupera el encuadre inicial. El botón **Ayuda** resume los controles.

Para cambiar la persona central, utiliza **Centrar la rueda en…** e introduce un nombre o un número Sosa de la rueda actual. La persona central es S1, su padre S2 y su madre S3. En una posición n, las posiciones de los padres son 2n y 2n+1. **Volver a mí** vuelve a la persona inicial. El control de la parte superior ajusta el número de generaciones, hasta 15 según el árbol. Los totales distinguen entre personas y casillas ocupadas.

Elige el idioma en la interfaz. Los nombres, los lugares y tus notas conservan el idioma original.

## Filtros y búsqueda

- En **Filtros**, elige una zona de nacimiento o de defunción. Usa Mayús o Ctrl/⌘ y haz clic para añadir otras. El filtro geográfico emplea la declaración GEDCOM `PLAC FORM` o una división administrativa reconocida de Francia, Bélgica, el Reino Unido o Irlanda cuando el contexto concuerda. Los lugares inciertos se conservan en la ficha.
- Combina años de nacimiento, un año en que la persona estuviera viva y acontecimientos históricos. Si desmarcas la opción que exige todos los acontecimientos elegidos, basta con uno. Cuando faltan fechas, el programa puede estimar un intervalo de 40 años. El resultado es orientativo.
- Una casilla vacía y atenuada representa a un progenitor aún por localizar. **Desconocido** aparece cuando un acta declara expresamente que ese progenitor es desconocido. La rama termina ahí. Un dato ausente, una defunción o un nombre como «Desconocido» no acreditan esa circunstancia. **Sin nombre** designa a una persona que tiene un registro sin nombre.
- **Borrar los filtros** restablece todas las ramas y conserva el idioma y los países seleccionados.

El buscador de antepasados dentro de la rueda mantiene la persona central. Busca nombres y apellidos completos o parciales sin distinguir mayúsculas ni tildes. La lista muestra un resultado por posición Sosa. Haz clic o usa las flechas y pulsa Intro para resaltar solo esa posición y abrir su ficha. Si queda fuera de las generaciones visibles, puedes ampliar la profundidad. Esc cierra la lista. Borrar la búsqueda conserva los demás filtros. Las personas vivas ocultas quedan fuera de la búsqueda y del recuento.

## Países y territorios históricos

En **Historia** puedes elegir los catálogos de Francia, Reino Unido e Irlanda, Bélgica e Internacional. La selección de países es independiente del idioma. Un acontecimiento presente en varios catálogos se muestra una sola vez.

**Con vida durante… (historia)** comprueba las fechas. La opción de presencia en el territorio también comprueba que el lugar de nacimiento o defunción perteneciera al territorio **en aquel momento**. Nacer en un lugar aporta un indicio sobre la presencia allí. Puedes incluir los lugares inciertos. Los acontecimientos internacionales no tienen requisito territorial.

## Implexos

Hay un implexo cuando desciendes de un mismo antepasado por varias ramas. En **Vista**, el modo **Implexos** reúne las apariciones de esa persona en una sola casilla. **Sosa clásico** muestra cada posición numerada por separado. La ficha enumera los caminos Sosa. La vista agrupada puede reordenar las ramas.

Si dos o más hijos del disco comparten ambos progenitores, un trazo común conecta a los padres y de él sale una flecha hacia cada hijo. Otras conexiones pueden aparecer como cintas individuales. Los indicadores ★ y ! corresponden a su propio camino. En **Filtros**, activa **Implexos** para resaltar los caminos desde los antepasados compartidos hasta el hijo en el que vuelven a unirse. Al desactivarlo desaparece el resaltado morado y se mantienen la vista y las conexiones. La agrupación se basa en los registros del GEDCOM. Dos registros distintos conservan casillas distintas aunque coincidan sus nombres y fechas.

## Imprimir y exportar

Abre la función de impresión y exportación en la parte superior de la rueda. Puedes generar un PDF o un SVG. Antes de compartirlo, comprueba el ajuste de ocultación de personas vivas. Una rueda guardada como HTML puede contener datos privados. Consulta las [instrucciones de impresión y exportación en inglés](docs/EXPORT.en.md).

## Modo avanzado con Python

Descarga el ZIP de la rama `main` desde el menú **Code** de GitHub. Descomprímelo en una carpeta de trabajo privada e instala [Python 3](https://www.python.org/downloads/). Ejecuta **lancer.command** en macOS o **lancer.bat** en Windows. Desde un terminal abierto en esa carpeta también puedes ejecutar `python3 disque.py` en macOS o `py -3 disque.py` en Windows.

La versión de terminal de este repositorio ofrece francés e inglés. Elige 1 o 2, busca **François Exemple**, confirma el número y responde «o» en francés o «y» en inglés para usar el ejemplo. Pulsa Intro para omitir Obsidian. Se abrirá **disque.html** en el navegador. Puedes cambiar el idioma con `--fr`, `--en` o el ajuste `"langue"` de **reglages.json**.

### Tu árbol con Python

Descomprime otra copia fuera del repositorio y pon allí una copia de tu GEDCOM. Guarda un solo GEDCOM personal en esa carpeta y comprueba el nombre del archivo propuesto. Elige la persona central y responde a las preguntas sobre personas vivas y Obsidian. Cada ejecución actualiza **disque.html** y vuelve a utilizar los ajustes guardados. Para responder de nuevo a las preguntas, cambia el nombre de **reglages.json**.

### Notas de investigación y Obsidian

La integración con Obsidian es opcional. Empieza con un almacén de prueba. Los números Sosa de las notas se refieren a la persona central de la investigación. Con un almacén ya configurado, **modifier.command**, **modifier.bat** o `python3 compagnon.py` abren la edición local. Revisa la vista previa antes de confirmar. El servicio solo se ejecuta en tu ordenador. Detenlo al terminar. Puedes seguir abriendo **disque.html** en el navegador.

Consulta la [guía de edición y restauración](GUIDE.en.md#editing-research-from-the-disk), el [cuaderno de investigación](docs/CARNET.en.md) y la [guía de edición del árbol y exportación GEDCOM](docs/ARBRE.en.md). Estos recursos están en inglés.

## Comunicar un problema o proponer una mejora

Abre **Comunicar un problema / Proponer una mejora**. Elige el motivo, completa y revisa el texto y, después, cópialo o guárdalo. Tú decides si lo envías y a quién. Elimina nombres privados, fechas y rutas de archivos personales. Si puedes, reproduce el problema con el árbol ficticio. En el modo Python, `python3 disque.py --report=problem` muestra la plantilla en el terminal.
