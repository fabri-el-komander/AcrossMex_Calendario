# app.py — Booking Board súper simple (Across Mexico)
# Campos: supplier, fecha, hora inicio/fin, cliente, pax, servicio, status (hold/booked)
# Export: ICS (todo / filtrado por supplier)
# SQLAlchemy 2.x compatible

import io
from datetime import datetime, date, time

import streamlit as st
import pandas as pd
from sqlalchemy import create_engine, text
from ics import Calendar, Event

st.set_page_config(page_title="Across Mexico | Booking Board", layout="wide")

# --------- DB (SQLite) ---------
engine = create_engine("sqlite:///data.db", connect_args={"check_same_thread": False})

def ensure_table():
    with engine.begin() as conn:
        conn.exec_driver_sql("""
        CREATE TABLE IF NOT EXISTS events (
            event_id TEXT PRIMARY KEY,
            supplier_name TEXT,
            date TEXT,            -- YYYY-MM-DD
            start_time TEXT,      -- HH:MM
            end_time TEXT,        -- HH:MM
            client_name TEXT,
            pax INTEGER,
            service TEXT,
            status TEXT           -- hold | booked
        );
        """)

def load_df() -> pd.DataFrame:
    try:
        return pd.read_sql("SELECT * FROM events", engine)
    except Exception:
        return pd.DataFrame(columns=["event_id","supplier_name","date","start_time","end_time",
                                     "client_name","pax","service","status"])

def upsert_row(row: dict):
    df = pd.DataFrame([row])
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM events WHERE event_id = :id"), {"id": row["event_id"]})
        df.to_sql("events", conn, if_exists="append", index=False)

def delete_event(event_id: str):
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM events WHERE event_id = :id"), {"id": event_id})

def import_csv_df(df: pd.DataFrame):
    # Validación mínima de columnas
    required = {"event_id","supplier_name","date","start_time","end_time","client_name","pax","service","status"}
    if not required.issubset(set(df.columns)):
        missing = required - set(df.columns)
        raise ValueError(f"Faltan columnas: {', '.join(missing)}")
    with engine.begin() as conn:
        df.to_sql("events", conn, if_exists="append", index=False)

ensure_table()

st.title("📒 Booking Board — Across Mexico (simple)")

df = load_df()

# --------- Importar CSV (subir archivo o usar ejemplo del repo) ---------
with st.sidebar:
    st.header("Datos")
    up = st.file_uploader("Subir CSV (events_simple.csv)", type=["csv"])
    if up is not None:
        try:
            df_new = pd.read_csv(up)
            import_csv_df(df_new)
            st.success("CSV importado.")
        except Exception as e:
            st.error(f"No se pudo importar: {e}")
    if st.button("Cargar CSV de ejemplo (si existe en repo)"):
        try:
            df_example = pd.read_csv("events_simple.csv")
            import_csv_df(df_example)
            st.success("Ejemplo importado.")
        except Exception as e:
            st.error(f"No se pudo cargar: {e}")
    st.markdown("---")
    st.caption("Tip: Exportá un .ics y subilo a tu Google Calendar (Configuración → Importar).")

# --------- Filtros simples ---------
colf1, colf2 = st.columns([2,1])
with colf1:
    suppliers = ["(Todos)"] + (sorted(df["supplier_name"].dropna().unique().tolist()) if not df.empty else [])
    supplier_sel = st.selectbox("Filtrar por supplier", suppliers)
with colf2:
    status_opt = ["(Todos)","booked","hold"]
    status_sel = st.selectbox("Filtrar por status", status_opt, index=0)

fdf = df.copy()
if not fdf.empty:
    if supplier_sel != "(Todos)":
        fdf = fdf[fdf["supplier_name"] == supplier_sel]
    if status_sel != "(Todos)":
        fdf = fdf[fdf["status"] == status_sel]

# --------- Form para crear/editar ---------
st.subheader("Agregar / editar")
with st.form("simple_form", clear_on_submit=False):
    c1, c2, c3 = st.columns([1.2,1,1])
    with c1:
        supplier_name = st.text_input("Supplier", placeholder="Etien / Gaby / Mondrian Condesa / ...")
        client_name = st.text_input("Cliente", placeholder="Arturo Sánchez")
        service = st.text_input("Servicio", placeholder="Airport pickup / Food tour / ...")
    with c2:
        the_date = st.date_input("Fecha", value=date.today())
        start_t  = st.time_input("Hora inicio", value=time(9,0))
        end_t    = st.time_input("Hora fin", value=time(10,0))
    with c3:
        pax = st.number_input("PAX", min_value=0, value=2)
        status = st.selectbox("Status", ["booked","hold"], index=0)
        event_id = st.text_input("ID (opcional)", placeholder="E1234 (si lo dejas vacío lo genero)")

    submitted = st.form_submit_button("Guardar/Actualizar")
    if submitted:
        eid = event_id.strip() if event_id.strip() else f"E{datetime.now().strftime('%Y%m%d%H%M%S')}"
        row = dict(
            event_id=eid,
            supplier_name=supplier_name.strip(),
            date=str(the_date),
            start_time=start_t.strftime("%H:%M"),
            end_time=end_t.strftime("%H:%M"),
            client_name=client_name.strip(),
            pax=int(pax),
            service=service.strip(),
            status=status
        )
        # Validaciones mínimas
        if not row["supplier_name"] or not row["client_name"] or not row["service"]:
            st.error("Supplier, Cliente y Servicio son obligatorios.")
        else:
            # Hora fin > inicio
            if datetime.combine(the_date, end_t) <= datetime.combine(the_date, start_t):
                st.error("La hora de fin debe ser mayor a la de inicio.")
            else:
                upsert_row(row)
                st.success(f"Guardado: {eid}")

# --------- Tabla ----------
st.subheader("Eventos")
if not fdf.empty:
    show = fdf.copy()
    show["start_dt"] = pd.to_datetime(show["date"] + " " + show["start_time"])
    show = show.sort_values("start_dt")[["event_id","supplier_name","date","start_time","end_time","client_name","pax","service","status"]]
    st.dataframe(show, use_container_width=True, hide_index=True)
else:
    st.info("No hay eventos para mostrar (todavía).")

# Borrar por ID
col_del1, col_del2 = st.columns([1,3])
with col_del1:
    del_id = st.text_input("Borrar por ID")
with col_del2:
    if st.button("Borrar"):
        if del_id.strip():
            delete_event(del_id.strip())
            st.warning(f"Evento {del_id.strip()} borrado.")

# --------- Export ICS ----------
st.subheader("Exportar a .ics (para Google Calendar)")
def df_to_ics_bytes(df_in: pd.DataFrame) -> bytes:
    cal_obj = Calendar()
    for _, r in df_in.iterrows():
        # Construir datetimes
        start_dt = pd.to_datetime(f"{r['date']} {r['start_time']}").to_pydatetime()
        end_dt   = pd.to_datetime(f"{r['date']} {r['end_time']}").to_pydatetime()
        title = f"{r['supplier_name']} — {r['service']} ({r['client_name']}, {int(r['pax'])} pax)"
        ev = Event()
        ev.name = title
        ev.begin = start_dt
        ev.end   = end_dt
        # Status iCalendar estándar
        ev.status = "CONFIRMED" if str(r["status"]).lower() == "booked" else "TENTATIVE"
        # Descripción breve
        ev.description = f"Supplier: {r['supplier_name']} | Cliente: {r['client_name']} | PAX: {int(r['pax'])} | Status: {r['status']}"
        cal_obj.events.add(ev)
    return str(cal_obj).encode("utf-8")

if not df.empty:
    # Todo (sin filtros)
    ics_all = df_to_ics_bytes(df.sort_values(["date","start_time"]))
    st.download_button("Descargar TODO en .ics", data=ics_all, file_name="across_calendar_all.ics", mime="text/calendar", use_container_width=True)

    # Por supplier (multi)
    sup_multi = st.multiselect("Elegí suppliers para exportar (opcional)", sorted(df["supplier_name"].unique().tolist()))
    if sup_multi:
        df_sup = df[df["supplier_name"].isin(sup_multi)].copy().sort_values(["date","start_time"])
        st.download_button(
            f"Descargar {len(sup_multi)} supplier(s) en .ics",
            data=df_to_ics_bytes(df_sup),
            file_name=f"suppliers_{len(sup_multi)}.ics",
            mime="text/calendar",
            use_container_width=True
        )
else:
    st.info("Cargá datos para poder exportar el .ics.")
