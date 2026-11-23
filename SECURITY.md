# Política de seguridad

## Alcance

Este repositorio es una demostración de portafolio con datos sintéticos. Aun así, trata
controles de identidad, clasificación de datos, aprobaciones humanas y auditoría, por lo que
las fallas de seguridad se toman en serio.

## Cómo reportar una vulnerabilidad

No abra un issue público con detalles explotables. Escriba a
`security@ceibo-dental.example` (dirección ficticia de la demostración) indicando:

- versión afectada;
- descripción del problema y su impacto;
- pasos mínimos para reproducirlo;
- cualquier mitigación sugerida.

Nos comprometemos a acusar recibo y coordinar una divulgación responsable.

## Datos y secretos

- El proyecto no contiene datos de pacientes reales ni claves de API.
- Los secretos se guardan en `<home>/secrets.json` con permisos `0600` o en variables de
  entorno; nunca se registran ni se devuelven por la API.
- Cualquier patrón con forma de clave (`sk-…`) se redacta en logs y trazas.

## Componentes de terceros

- Las herramientas GPL de voz (Piper, espeak-ng, phonemizer) se ejecutan como procesos o
  contenedores separados y nunca se importan dentro del paquete.
- Las dependencias se revisan con `pip-audit` y `gitleaks` en CI.
