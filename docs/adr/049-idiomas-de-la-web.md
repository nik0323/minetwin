# ADR-049: La web se traduce con el texto en español como clave
Fecha: 2026-12-26   Estado: aceptado

## Contexto
La web se muestra a personas de otros países mineros. Tiene cerca de mil textos, muchos con cifras en medio de la frase, y varios
vienen de la API (supuestos y sus notas).

## Decisión
- Seis idiomas: español, inglés, portugués, francés, chino simplificado y japonés.
- Cada texto se escribe en español dentro de `t("…")`, con `{0}` para los valores; `messages/<idioma>.json` lleva la traducción con el
  español como clave. Lo que viene de la API se traduce igual, por su texto. Sin traducción se ve el español.
- `msg("…")` marca los textos de las constantes. Su tipo no se puede mostrar sin pasar por `t`, así que
  olvidarlo no compila. No cubre el texto suelto: de eso se ocupa una prueba que busca español fuera de `t`.
- El idioma se guarda en una cookie. Sin elección previa se usa el que pide el navegador. Las direcciones no cambian.
- Una prueba exige que todos los idiomas tengan todos los textos y los mismos valores.

## Alternativas consideradas
- **next-intl u otra librería.** Resuelve plurales y rutas por idioma, que aquí no se usan, a cambio de otra dependencia.
- **Claves cortas (`home.title`).** El código deja de leerse solo y los textos de la API no tendrían clave.
- **Una dirección por idioma.** Ayuda a los buscadores. Se puede agregar al publicar.

## Consecuencias (positivas / negativas)
- (+) El código sigue siendo legible en español y agregar un idioma es agregar un archivo.
- (−) Corregir una frase en español obliga a actualizar su clave en los cinco archivos; la prueba avisa.
- (−) Las traducciones no las ha revisado un hablante nativo del rubro.
- (−) Los mensajes de error que arma la API con valores adentro siguen en español.
