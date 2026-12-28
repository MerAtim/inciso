# ADR-0013: Límite de frecuencia y de consultas simultáneas

* **Estado:** Aceptado
* **Fecha:** 2026-12-28

## Contexto

Una consulta ocupa la CPU cerca de un minuto (#31, #39). Sin límites en el endpoint, unas pocas preguntas seguidas dejan el servicio sin respuesta para todos. El ADR-0010 pide un límite de frecuencia por cliente (LLM06), y el ADR-0012 dejó fijos los límites de una consulta, pero no cuántas se aceptan.

## Opciones consideradas

* **Límites en memoria del proceso.** Simples y sin piezas nuevas. Alcanzan mientras la API corra en un solo proceso.
* **Almacén compartido (por ejemplo Redis).** Sirve con varios procesos o instancias, pero suma un servicio que hoy no hace falta.
* **Cola de espera para el modelo.** Con un minuto por consulta, la tercera de la cola espera tres: es mejor decir "ocupado" enseguida.

## Decisión

* **Límites en memoria**, aplicados en el endpoint antes de llamar al caso de uso.
* **Frecuencia: 5 consultas por cliente cada 10 minutos**, en ventana deslizante. El cliente es la IP. Al pasarlo, 429 con `Retry-After` en segundos hasta que se libere un lugar. Cuenta toda consulta aceptada, aunque después reciba 503: reintentar en un bucle no es gratis. Las preguntas inválidas (422) no cuentan, porque se rechazan antes de llegar al endpoint.
* **Simultáneas: 1 consulta en curso.** En CPU, dos a la vez tardan cada una el doble y ninguna termina antes. Si está lleno, 503 con `Retry-After: 60`, lo que tarda más o menos una consulta. El lugar se libera al terminar, también si la consulta falla.
* Los tres valores están en la configuración (`INCISO_RATE_LIMIT_REQUESTS`, `INCISO_RATE_LIMIT_WINDOW_SECONDS`, `INCISO_MAX_CONCURRENT_QUERIES`) y se ajustan midiendo.

## Consecuencias

* Positivas: un cliente solo no puede ocupar la CPU más de 5 minutos cada 10, y nunca hay más de una consulta usando el modelo.
* Negativas / costos aceptados: con un solo lugar, dos personas que preguntan a la vez reciben una respuesta y un 503. Para un proyecto de portafolio con poco tráfico es aceptable.
* Riesgos: varias personas detrás de una misma IP comparten el límite; alguien con muchas IP lo esquiva (el tope de simultáneas sigue protegiendo la CPU). Los clientes que no vuelven se borran de memoria cuando se acumulan 1000.

## Supuestos y datos faltantes

* La API corre en un solo proceso. Con varios, cada uno contaría por su lado: hay que pasar los límites a un almacén compartido.
* Detrás de un proxy, la IP sale de `X-Forwarded-For` solo si uvicorn confía en ese proxy (`forwarded_allow_ips`); si no, todos compartirían la IP del proxy. Se configura cuando la API se publique detrás de un proxy.
* Los valores son iniciales: se revisan con el uso real.
