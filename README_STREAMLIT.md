# Version Streamlit

Esta version publica el sistema como una app web con Streamlit.

## Ejecutar local

Instala dependencias:

```bash
pip install -r requirements.txt
```

Crea un archivo `.streamlit/secrets.toml` basado en `.streamlit/secrets.toml.example`:

```toml
APIFY_TOKEN = "tu_token"
APIFY_ACTOR_ID = "automly/google-maps-scraper"
```

Ejecuta:

```bash
streamlit run streamlit_app.py
```

## Subir a GitHub

Sube estos archivos al repositorio:

- `streamlit_app.py`
- `requirements.txt`
- `README_STREAMLIT.md`
- `.streamlit/secrets.toml.example`

No subas `.streamlit/secrets.toml` real.

## Publicar en Streamlit Cloud

1. Entra a `https://share.streamlit.io/`.
2. Conecta tu cuenta de GitHub.
3. Selecciona el repo.
4. Main file path: `streamlit_app.py`.
5. En `Advanced settings`, agrega secrets:

```toml
APIFY_TOKEN = "tu_token"
APIFY_ACTOR_ID = "automly/google-maps-scraper"
```

6. Deploy.

## Uso

1. Define tipo de cliente, ciudad, zonas y palabras clave.
2. Haz clic en `Buscar prospectos`.
3. Revisa la tabla priorizada.
4. Descarga `prospectos-priorizados.csv`.
