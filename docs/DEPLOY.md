# Publicar el proyecto (paso a paso, Windows 10)

## 1. Herramientas (si ya publicaste el proyecto 1, sáltate esto)

1. Git: <https://git-scm.com/download/win> (opciones por defecto).
2. Python 3.12: <https://www.python.org/downloads/windows/> y marcar **Add python.exe to PATH**.
3. VS Code con la extensión "Python". Para ver la base de datos: DBeaver (<https://dbeaver.io>).
4. Cuenta en <https://github.com>.

## 2. Preparar el repositorio local

```powershell
cd C:\datos
# descomprime plant-maintenance-analytics.zip aquí
cd plant-maintenance-analytics
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
python scripts\run_pipeline.py     # debe terminar con el paso [docs]
pytest -q                          # debe decir "86 passed, 18 skipped"
streamlit run app\Home.py          # abre http://localhost:8501
```

Las 18 pruebas que se saltan son las de PostgreSQL: solo corren si tienes un servidor (paso 6).

Si `pip install` falla con dbt, casi siempre es la versión de Python: usa 3.11 o 3.12.

## 3. Antes de subirlo

1. Lee [GUIA_ES.md](GUIA_ES.md) y completa la lista de `WHAT_I_BUILT.md`.
2. Abre `powerbi\mantenimiento_planta.pbip` en Power BI Desktop, pulsa **Actualizar** y compara las tarjetas con
   `powerbi\valores_esperados.csv` ([GUIA_POWERBI.md](../powerbi/GUIA_POWERBI.md), camino A; viene listo para
   `C:\datos\plant-maintenance-analytics`). Exporta las tres páginas a PNG para el README. Si guardaste desde Power BI,
   deja el proyecto como lo escribe el código antes de subirlo:
   `python scripts\pbip.py --forzar --carpeta C:\datos\plant-maintenance-analytics\exports\powerbi`, y corre `pytest -q`.
3. Cambia `<your-user>` por tu usuario de GitHub en `README.md`.
4. Revisa que no haya nada de tu empresa: ni datos, ni nombres, ni fotos, ni capturas.

## 4. Subir a GitHub

```powershell
git init
git add .
git commit -m "Plant maintenance analytics: dbt star schema, data quality rules, SQL analyses, Power BI project and app"
git branch -M main
# en GitHub: New repository > plant-maintenance-analytics (público, sin README) > copia la URL
git remote add origin https://github.com/<tu-usuario>/plant-maintenance-analytics.git
git push -u origin main
```

El repositorio pesa unos 40 MB por los datos y los CSV del modelo: es normal y está dentro de lo que GitHub acepta.
El archivo `.gitattributes` le dice a Git cómo tratar los fines de línea, así que no deberías ver avisos de `LF` y
`CRLF` al hacer `git add`. Si después de correr el proyecto `git status` muestra las imágenes como modificadas, es
normal: tu versión de las librerías las comprime distinto, pero son las mismas.

En la pestaña **Actions** deben quedar dos trabajos en verde: *Pipeline and tests (DuckDB)* y *Same project on PostgreSQL*.
El segundo levanta un PostgreSQL de verdad y comprueba que las 18 consultas dan lo mismo que en DuckDB.

## 5. Publicar la app gratis

1. <https://share.streamlit.io> > **Sign in with GitHub** > **New app**.
2. Repository: `<tu-usuario>/plant-maintenance-analytics` · Branch: `main` · Main file path: `app/Home.py`.
3. **Deploy**. La app solo necesita `requirements.txt` (pandas, plotly, streamlit): lee los CSV de `exports/powerbi`.

## 6. Opcional: correrlo en PostgreSQL en tu computador

1. Instala PostgreSQL 16 (<https://www.postgresql.org/download/windows/>).
2. En pgAdmin o en `psql`: `create role pma login password 'pma'; create database pma owner pma;`
3. En PowerShell:

```powershell
pip install dbt-postgres psycopg2-binary
$env:PMA_PG_PORT = "5432"
python scripts\run_pipeline.py --target postgres
$env:PMA_TEST_POSTGRES = "1"
pytest tests\test_postgres_parity.py
```

Vale la pena hacerlo una vez: poder decir "lo corrí en PostgreSQL" con conocimiento de causa pesa en una entrevista.

## 7. Mantener

- Cambios locales: `git add . ; git commit -m "mensaje" ; git push`. La app se actualiza sola.
- Si cambias `config/plant.yaml`, corre `python scripts\run_pipeline.py --simulate` y después `pytest -q`: las pruebas
  te dicen qué cifras del README y de la guía de Power BI quedaron viejas.
- `data/warehouse/` y `transform/target/` no se suben (están en `.gitignore`): se regeneran con el pipeline.

## 8. Para LinkedIn

Ideas de publicación que salen de este proyecto, todas con datos simulados:

1. La gráfica "sin limpiar contra limpio": 60 órdenes con el año mal digitado multiplican el MTTR por 8.
2. El cumplimiento del preventivo como indicador adelantado (gráfica 05).
3. Por qué el MTBF de la planta no es el promedio de los MTBF de las máquinas.
4. Un video de un minuto del informe de Power BI usando los segmentadores.

Tu oficio sí; tu empresa no. Habla de lo que sabes de mantenimiento, nunca de datos, nombres o fotos de tu planta.
