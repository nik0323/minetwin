# ADR-021: Mapeo litología → dominio por descripción, escrito a mano y verificado
Fecha: 2026-12-14   Estado: aceptado

## Contexto
La tabla de codificación entregada (`Lithologies_Domain_Codification___Agrupation.csv`) agrupa
las litologías en 8 dominios, pero está en formato ancho y no tabular (Q14): cada bloque de
columnas lista descripciones, el nombre del dominio aparece solo en la primera fila del bloque y
los códigos de dominio están en un pie de tabla. Además, 887 intervalos tienen Rock_Code 13
("Marble Breccia") sin `Rock_Domain` (Q10). El PLAN §5.1 proponía `domain_mapping` con clave
`rock_type`, pero en los datos ese código no es único: `MRBX` aparece como "Marble Breccia" (887)
y como "Mixed Breccia" (2), y `MRBA` como "Marble Banded" (231) y como "Marble Breccia" (1).

## Decisión
- `configs/domain_mapping.csv` (versionado): una fila por **descripción**, con `rock_type`
  canónico, `domain`, `domain_code` (1–8, del pie de la tabla original) y `domain_group` (el
  bloque de la tabla original: Host_Rock, Minz_Host, Breccia, Intrusive, Others). Los nombres se
  copian tal cual del original, erratas incluidas ("Hornfelds", "Quartz diorte porphy").
- El dominio de cada litología sale de su descripción (Q10: "Marble Breccia" → Breccia). `Rock_Code`
  y `Rock_Domain` de los datos no se usan para asignar; quedan en bronze.
- Regla **Q14** en silver: va a cuarentena la litología sin descripción, con una descripción que
  no está en el mapeo, o cuyo `rock_type` es el código canónico de **otra descripción con otro
  dominio** (`MRBA` + "Marble Breccia": Marble ≠ Breccia). Si ambos llevan al mismo dominio
  (`MRBX` + "Mixed Breccia", ambos Breccia) se acepta.
- `parse_codification_table` lee la tabla ancha original y `compare_with_codification` la contrasta
  con el CSV escrito a mano; una prueba de integración exige que no haya diferencias.
- `domain_mapping` se publica también como tabla silver.

## Alternativas consideradas
- **Clave `rock_type` (PLAN §5.1):** ambigua en los datos; obligaría a elegir una descripción para
  `MRBX` y `MRBA` y a reasignar en silencio los registros que no calzan.
- **Generar el mapeo solo con el parser:** el parser depende de la disposición exacta de un archivo
  ancho hecho a mano; un CSV largo versionado se revisa en un diff y no se rompe si cambia el
  formato. Se conservan los dos: el CSV es la fuente y el parser, el control.
- **Usar `Rock_Code`:** el código 13 no existe en la codificación nueva (8 dominios) y un registro
  tiene código 2 (Fine-clastic) con descripción de brecha.

## Consecuencias (positivas / negativas)
- (+) Las 9 596 litologías de silver tienen dominio; Q10 queda resuelto con trazabilidad al original.
- (+) Un cambio en la codificación del profesor hace fallar la prueba de contraste en vez de pasar
  inadvertido.
- (−) Una litología queda en cuarentena por Q14 (08QD-565, 54.44–82.29 m); hay que confirmar con el
  profesor si es mármol bandeado o brecha de mármol.
- (−) El parser de la tabla ancha es específico de ese archivo.
