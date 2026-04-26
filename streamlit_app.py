import os
import re
from io import StringIO

import pandas as pd
import requests
import streamlit as st


APP_VERSION = "2026-04-26.1"
DEFAULT_ACTOR_ID = "automly/google-maps-scraper"

DEFAULT_ZONES = [
    "Polanco",
    "Roma Norte",
    "Condesa",
    "Del Valle",
    "Santa Fe",
    "Coyoacan",
    "San Angel",
]

DEFAULT_KEYWORDS = [
    "clinica estetica",
    "medicina estetica",
    "botox",
    "acido hialuronico",
    "depilacion laser",
    "rellenos faciales",
]

FIELD_ALIASES = {
    "nombre": ["nombre", "title", "name", "placeName", "businessName"],
    "zona": ["zona", "neighborhood", "borough", "city", "municipality", "searchString"],
    "direccion": ["direccion", "address", "street", "formattedAddress"],
    "telefono": ["telefono", "phone", "phoneNumber", "internationalPhoneNumber", "contactPhone"],
    "website": ["website", "web", "site", "domain"],
    "maps_url": ["maps_url", "mapsUrl", "googleMapsUrl", "placeUrl", "url"],
    "categoria": ["categoria", "categoryName", "categories", "category", "type"],
    "instagram": ["instagram", "instagramUrl", "socialInstagram"],
    "rating": ["rating", "totalScore", "stars", "score"],
    "resenas": ["resenas", "reviewsCount", "reviewCount", "reviews", "totalReviews"],
    "servicios": ["servicios", "services", "description", "about"],
    "tiene_web": ["tiene_web", "hasWebsite"],
    "web_premium": ["web_premium", "premiumWebsite"],
    "whatsapp_visible": ["whatsapp_visible", "whatsappVisible"],
    "instagram_activo": ["instagram_activo", "instagramActive"],
    "fotos_buenas": ["fotos_buenas", "goodPhotos", "imageUrl"],
    "notas": ["notas", "notes", "description", "snippet"],
}

HIGH_TICKET_TERMS = [
    "botox",
    "acido hialuronico",
    "ácido hialurónico",
    "relleno",
    "rellenos",
    "laser",
    "láser",
    "depilacion",
    "depilación",
    "remodelacion",
    "remodelación",
    "bioestimulador",
    "bioestimuladores",
    "medicina estetica",
    "medicina estética",
    "premium",
    "especialista",
    "clinica",
    "clínica",
    "despacho",
    "consultorio",
    "agencia",
    "studio",
    "boutique",
    "servicio",
    "profesional",
]


def read_secret(name: str, default: str = "") -> str:
    try:
        return st.secrets.get(name, default)
    except Exception:
        return os.environ.get(name, default)


def clean(value) -> str:
    if value is None:
        return ""
    if pd.isna(value):
        return ""
    return str(value).strip()


def normalize_key(value: str) -> str:
    return re.sub(r"[\s_-]+", "", clean(value).lower().lstrip("\ufeff"))


def truthy(value) -> bool:
    return clean(value).lower() in {"si", "sí", "true", "1", "yes", "activo", "active"}


def split_lines(value: str) -> list[str]:
    return [item.strip() for item in re.split(r"\n|,", clean(value)) if item.strip()]


def get_aliased(row: dict, key: str) -> str:
    normalized = {normalize_key(column): value for column, value in row.items()}
    for alias in FIELD_ALIASES.get(key, [key]):
        value = normalized.get(normalize_key(alias), "")
        if clean(value):
            return clean(value)
    return ""


def pick_zone(row: dict) -> str:
    explicit_zone = get_aliased(row, "zona")
    if explicit_zone and "clinica" not in explicit_zone.lower():
        return explicit_zone

    address = get_aliased(row, "direccion")
    known_zones = [
        "Polanco",
        "Roma Norte",
        "Condesa",
        "Del Valle",
        "Santa Fe",
        "Coyoacan",
        "Coyoacán",
        "San Angel",
        "San Ángel",
        "Napoles",
        "Nápoles",
        "Lomas de Chapultepec",
    ]
    for zone in known_zones:
        if zone.lower() in address.lower():
            return zone
    return explicit_zone


def normalize_item(item: dict) -> dict:
    image_url = ""
    if isinstance(item.get("imageUrls"), list) and item.get("imageUrls"):
        image_url = item["imageUrls"][0]
    else:
        image_url = clean(item.get("imageUrl"))

    return {
        "title": item.get("title") or item.get("name") or item.get("placeName") or "",
        "categoryName": item.get("categoryName") or item.get("category") or "",
        "address": item.get("address") or item.get("formattedAddress") or "",
        "neighborhood": item.get("neighborhood") or item.get("city") or "",
        "phone": item.get("phone") or item.get("phoneNumber") or item.get("internationalPhoneNumber") or "",
        "website": item.get("website") or item.get("urlWebsite") or "",
        "totalScore": item.get("totalScore") or item.get("rating") or "",
        "reviewsCount": item.get("reviewsCount") or item.get("reviewCount") or item.get("reviews") or "",
        "searchString": item.get("searchString") or item.get("query") or "",
        "imageUrl": image_url,
        "placeUrl": item.get("placeUrl") or item.get("url") or item.get("googleMapsUrl") or "",
    }


def normalize_prospect(row: dict) -> dict:
    website = get_aliased(row, "website")
    photo_signal = get_aliased(row, "fotos_buenas")
    services = get_aliased(row, "servicios") or get_aliased(row, "categoria")

    return {
        "nombre": get_aliased(row, "nombre"),
        "zona": pick_zone(row),
        "direccion": get_aliased(row, "direccion"),
        "telefono": get_aliased(row, "telefono"),
        "website": website,
        "maps_url": get_aliased(row, "maps_url"),
        "categoria": get_aliased(row, "categoria"),
        "instagram": get_aliased(row, "instagram"),
        "rating": get_aliased(row, "rating"),
        "resenas": get_aliased(row, "resenas"),
        "servicios": services,
        "tiene_web": get_aliased(row, "tiene_web") or ("si" if website else "no"),
        "web_premium": get_aliased(row, "web_premium"),
        "whatsapp_visible": get_aliased(row, "whatsapp_visible"),
        "instagram_activo": get_aliased(row, "instagram_activo"),
        "fotos_buenas": "si" if photo_signal else "",
        "notas": get_aliased(row, "notas"),
    }


def matches_terms(text: str, terms: list[str]) -> bool:
    normalized_text = clean(text).lower()
    return any(clean(term).lower() in normalized_text for term in terms if clean(term))


def score_prospect(prospect: dict, client_type: str, keywords: list[str]) -> tuple[int, str, list[str]]:
    reasons = []
    score = 0

    try:
        rating = float(clean(prospect.get("rating")) or 0)
    except ValueError:
        rating = 0

    try:
        reviews = int(float(clean(prospect.get("resenas")) or 0))
    except ValueError:
        reviews = 0

    has_website = truthy(prospect.get("tiene_web")) or bool(clean(prospect.get("website")))
    premium_website = truthy(prospect.get("web_premium"))
    whatsapp_visible = truthy(prospect.get("whatsapp_visible"))
    instagram_active = truthy(prospect.get("instagram_activo")) or bool(clean(prospect.get("instagram")))
    good_photos = truthy(prospect.get("fotos_buenas"))

    text = " ".join([
        clean(prospect.get("nombre")),
        clean(prospect.get("categoria")),
        clean(prospect.get("servicios")),
        clean(prospect.get("notas")),
    ])

    relevant_terms = [client_type, *split_lines(client_type), *keywords]
    high_ticket_terms = [*HIGH_TICKET_TERMS, *keywords]

    if not has_website:
        score += 40
        reasons.append("no tiene pagina web")
    elif not premium_website:
        score += 30
        reasons.append("web mejorable")

    if matches_terms(text, relevant_terms):
        score += 15
        reasons.append("nicho correcto")

    if matches_terms(text, high_ticket_terms):
        score += 25
        reasons.append("servicios atractivos")

    if reviews >= 50:
        score += 20
        reasons.append("traccion en Google")
    elif reviews >= 15:
        score += 10
        reasons.append("reseñas suficientes")

    if rating >= 4.5:
        score += 15
        reasons.append("buena reputacion")

    if instagram_active:
        score += 15
        reasons.append("Instagram activo")

    if not whatsapp_visible:
        score += 10
        reasons.append("WhatsApp poco visible")

    if good_photos and not premium_website:
        score += 10
        reasons.append("buen material visual sin landing fuerte")

    if clean(prospect.get("telefono")):
        score += 5
        reasons.append("contacto disponible")

    score = min(score, 100)
    priority = "alta" if score >= 80 else "media" if score >= 50 else "baja"
    return score, priority, reasons


def build_diagnosis(prospect: dict, client_type: str) -> str:
    has_website = truthy(prospect.get("tiene_web")) or bool(clean(prospect.get("website")))
    zone = f" en {prospect['zona']}" if clean(prospect.get("zona")) else ""
    reputation = "ya tiene buena confianza publica" if float(clean(prospect.get("rating")) or 0) >= 4.5 else "puede reforzar su confianza digital"

    if not has_website:
        return f"{prospect['nombre']}{zone} {reputation}, pero en Google Maps no aparece una pagina web clara. La oportunidad es crear una landing para {client_type} que convierta busquedas locales e Instagram en mensajes por WhatsApp."

    if not truthy(prospect.get("web_premium")):
        return f"{prospect['nombre']}{zone} tiene sitio web en Google Maps, pero puede requerir una revision visual y comercial. Conviene proponer una pagina mas clara, rapida y orientada a generar prospectos."

    return f"{prospect['nombre']}{zone} ya tiene una presencia razonable. Se puede abordar con una propuesta de optimizacion: mejor conversion, medicion de leads y landing para sus servicios principales."


def build_message(prospect: dict, client_type: str, city: str) -> str:
    zone = f" en {prospect['zona']}" if clean(prospect.get("zona")) else f" en {city}"
    services = f" Vi que manejan servicios como {prospect['servicios']}." if clean(prospect.get("servicios")) else ""
    has_website = truthy(prospect.get("tiene_web")) or bool(clean(prospect.get("website")))
    opportunity = (
        "tambien vi que tienen sitio web, pero podria comunicar mejor sus servicios y llevar mas directo a WhatsApp"
        if has_website
        else "tambien note que en Google Maps no aparece una pagina web clara enfocada en mostrar sus servicios y recibir prospectos por WhatsApp"
    )

    return (
        f"Hola, vi su negocio{zone} y me llamo la atencion su presencia y reseñas.{services}\n\n"
        f"Estoy en {city} y ayudo a {client_type} a crear paginas web profesionales enfocadas en convertir visitas de Google e Instagram en mensajes por WhatsApp.\n\n"
        f"Me tome un momento para revisar su presencia digital y {opportunity}.\n\n"
        "¿Te gustaria que te mande una muestra visual gratuita de como podria verse una pagina para su negocio?"
    )


def build_queries(keywords: list[str], zones: list[str], city: str) -> list[str]:
    return [f"{keyword} {zone} {city}" for zone in zones for keyword in keywords]


def run_apify_search(token: str, actor_id: str, queries: list[str], max_results: int) -> list[dict]:
    actor_path = actor_id.replace("/", "~")
    url = f"https://api.apify.com/v2/acts/{actor_path}/run-sync-get-dataset-items"
    params = {
        "token": token,
        "format": "json",
        "clean": "true",
        "timeout": "300",
        "maxItems": len(queries) * max_results,
    }
    payload = {
        "searchStringsArray": queries,
        "maxCrawledPlacesPerSearch": max_results,
        "maxResultsPerSearch": max_results,
        "language": "es",
        "countryCode": "mx",
        "enableGridSearch": False,
        "skipClosedPlaces": True,
        "includeWebResults": False,
        "includeImages": True,
        "includeReviews": False,
        "includeOpeningHours": False,
    }

    response = requests.post(url, params=params, json=payload, timeout=330)
    if not response.ok:
        raise RuntimeError(f"Apify respondio {response.status_code}: {response.text[:500]}")
    return response.json()


def score_dataframe(df: pd.DataFrame, client_type: str, city: str, keywords: list[str]) -> pd.DataFrame:
    prospects = []
    for row in df.fillna("").to_dict(orient="records"):
        prospect = normalize_prospect(row)
        if not prospect["nombre"]:
            continue
        score, priority, reasons = score_prospect(prospect, client_type, keywords)
        prospect["score"] = score
        prospect["prioridad"] = priority
        prospect["razones"] = ", ".join(reasons)
        prospect["diagnostico"] = build_diagnosis(prospect, client_type)
        prospect["mensaje_whatsapp"] = build_message(prospect, client_type, city)
        prospects.append(prospect)

    if not prospects:
        return pd.DataFrame()

    result = pd.DataFrame(prospects)
    return result.sort_values(["score", "resenas"], ascending=[False, False])


st.set_page_config(page_title="Prospeccion IA", page_icon="📍", layout="wide")

st.title("Prospeccion IA")
st.caption(f"Version {APP_VERSION} · Google Maps + Apify + scoring")

with st.sidebar:
    st.header("Busqueda")
    client_type = st.text_input("Tipo de cliente", "clinicas esteticas")
    city = st.text_input("Ciudad", "CDMX")
    zones_text = st.text_area("Zonas", "\n".join(DEFAULT_ZONES), height=150)
    keywords_text = st.text_area("Palabras clave", "\n".join(DEFAULT_KEYWORDS), height=150)
    max_results = st.number_input("Resultados por busqueda", min_value=5, max_value=50, value=15, step=5)
    actor_id = st.text_input("Apify Actor", read_secret("APIFY_ACTOR_ID", DEFAULT_ACTOR_ID))

    secret_token = read_secret("APIFY_TOKEN")
    token_input = st.text_input(
        "APIFY_TOKEN",
        value="",
        type="password",
        help="En Streamlit Cloud usa Secrets. Localmente puedes pegarlo aqui.",
    )
    token = token_input or secret_token

    zones = split_lines(zones_text)
    keywords = split_lines(keywords_text)
    queries = build_queries(keywords, zones, city)

    estimated_max_prospects = len(queries) * int(max_results)
    st.caption(f"{len(queries)} busquedas configuradas")
    metric_a, metric_b = st.columns(2)
    metric_a.metric("Busquedas", len(queries))
    metric_b.metric("Prospectos max.", estimated_max_prospects)
    st.caption("Este maximo controla lo que se pide a Apify. Reduce zonas, palabras clave o resultados por busqueda para cuidar costo.")
    with st.expander("Ver busquedas"):
        st.code("\n".join(queries), language="text")

tab_search, tab_import = st.tabs(["Buscar en Google Maps", "Importar CSV"])

with tab_search:
    st.subheader("Busqueda automatica")
    st.write("Ejecuta las busquedas configuradas, normaliza los resultados y aplica scoring.")

    if st.button("Buscar prospectos", type="primary"):
        if not token:
            st.error("Falta APIFY_TOKEN. Agregalo en Streamlit Secrets o pegalo en la barra lateral.")
        elif not queries:
            st.error("Agrega al menos una zona y una palabra clave.")
        else:
            with st.spinner("Buscando en Google Maps con Apify. Puede tardar varios minutos..."):
                try:
                    raw_items = run_apify_search(token, actor_id, queries, int(max_results))
                    normalized_items = [normalize_item(item) for item in raw_items]
                    source_df = pd.DataFrame(normalized_items)
                    scored_df = score_dataframe(source_df, client_type, city, keywords)
                    st.session_state["source_df"] = source_df
                    st.session_state["scored_df"] = scored_df
                    st.success(f"Listo: {len(scored_df)} prospectos encontrados y scoreados.")
                except Exception as error:
                    st.error(str(error))

with tab_import:
    st.subheader("Importar CSV")
    uploaded = st.file_uploader("Sube un CSV exportado de Google Maps / Apify", type=["csv"])
    pasted_csv = st.text_area("O pega aqui tu CSV", height=180)

    if st.button("Analizar CSV"):
        try:
            if uploaded:
                source_df = pd.read_csv(uploaded)
            elif pasted_csv.strip():
                source_df = pd.read_csv(StringIO(pasted_csv))
            else:
                st.error("Sube o pega un CSV primero.")
                source_df = pd.DataFrame()

            if not source_df.empty:
                scored_df = score_dataframe(source_df, client_type, city, keywords)
                st.session_state["source_df"] = source_df
                st.session_state["scored_df"] = scored_df
                st.success(f"Listo: {len(scored_df)} prospectos scoreados.")
        except Exception as error:
            st.error(f"No pude leer el CSV: {error}")

scored_df = st.session_state.get("scored_df", pd.DataFrame())

st.divider()
st.subheader("Prospectos priorizados")

if scored_df.empty:
    st.info("Busca prospectos o importa un CSV para ver resultados.")
else:
    col1, col2, col3 = st.columns(3)
    with col1:
        priority_filter = st.selectbox("Prioridad", ["todas", "alta", "media", "baja"])
    with col2:
        zone_filter = st.text_input("Filtrar zona")
    with col3:
        min_score = st.slider("Score minimo", 0, 100, 0)

    filtered_df = scored_df.copy()
    if priority_filter != "todas":
        filtered_df = filtered_df[filtered_df["prioridad"] == priority_filter]
    if zone_filter:
        filtered_df = filtered_df[filtered_df["zona"].str.contains(zone_filter, case=False, na=False)]
    filtered_df = filtered_df[filtered_df["score"] >= min_score]

    st.metric("Prospectos", len(filtered_df))

    display_df = filtered_df.copy()
    if "maps_url" in display_df.columns:
        display_df["google_maps"] = display_df["maps_url"]

    visible_columns = [
        "score",
        "prioridad",
        "nombre",
        "zona",
        "telefono",
        "google_maps",
        "website",
        "rating",
        "resenas",
        "razones",
        "diagnostico",
        "mensaje_whatsapp",
    ]
    st.dataframe(
        display_df[visible_columns],
        use_container_width=True,
        hide_index=True,
        column_config={
            "google_maps": st.column_config.LinkColumn("Google Maps"),
            "website": st.column_config.LinkColumn("Web"),
        },
    )

    st.download_button(
        "Descargar CSV priorizado",
        data=filtered_df.to_csv(index=False).encode("utf-8"),
        file_name="prospectos-priorizados.csv",
        mime="text/csv",
    )

    st.subheader("Mensajes")
    for _, row in filtered_df.head(10).iterrows():
        with st.expander(f"{row['score']} · {row['prioridad']} · {row['nombre']}"):
            st.write(row["diagnostico"])
            st.text_area("Mensaje WhatsApp", row["mensaje_whatsapp"], height=180, key=f"msg_{row['nombre']}_{row['score']}")
