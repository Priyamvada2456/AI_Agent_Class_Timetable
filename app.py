import streamlit as st
import pandas as pd
from datetime import datetime, timedelta, time
from dateutil import parser
import pytz
from ics import Calendar, Event


TIMEZONE = "Asia/Kolkata"
WEEKS_FOR_ICS = 12


DEFAULT_TEXT = {
    "Monday": "9:30-10:30,10:30-11:30,11:30-12:30(classes),2-5(lab),5:30-7:00(class)",
    "Tuesday": "8:30-9:30(class),9:30-10:30(free),10:30-11:30,11:30-12:30(class)",
    "Wednesday": "9:30-11:00(class)",
    "Thursday": "8:30-9:30,9:30-10:30(class),10:30-11:30(free),11:30-12:30(class),2-5(lab),5:30-7:30(class)",
    "Friday": "9:30-11:00(class)",
    "Saturday": "",
    "Sunday": ""
}
WEEKDAYS = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]

st.set_page_config(page_title="Class Timetable Agent", layout="wide")
st.title(" Class Timetable Agent")

st.markdown("""
This app generates a **clean and formal class timetable** automatically.
You can edit any day's slots below, then click **Generate Timetable**.
""")


user_input = {}
with st.form("schedule_form"):
    for day in WEEKDAYS:
        user_input[day] = st.text_input(day, value=DEFAULT_TEXT.get(day, ""))
    submitted = st.form_submit_button("Generate Timetable")


def parse_slot_text(slot_text):
    s = slot_text.strip()
    label = ""
    if "(" in s and ")" in s:
        idx1 = s.find("("); idx2 = s.find(")")
        label = s[idx1+1:idx2].strip(); s = s[:idx1].strip()
    if "-" not in s: return None
    a,b = s.split("-",1)
    def norm(tstr):
        tstr = tstr.strip()
        if ":" in tstr:
            dt = parser.parse(tstr); hr, mn = dt.hour, dt.minute
        else:
            hr, mn = int(tstr), 0
        if 1 <= hr <= 6: hr += 12
        return time(hr, mn)
    try:
        start_t = norm(a); end_t = norm(b)
    except: return None
    return {"start": start_t, "end": end_t, "label": label or "class"}

def build_schedule_dict(inputs):
    rows=[]
    for day,text in inputs.items():
        if not text.strip(): continue
        for p in [x.strip() for x in text.split(",") if x.strip()]:
            parsed = parse_slot_text(p)
            if parsed:
                start,end = parsed["start"], parsed["end"]
                dt_start = datetime.combine(datetime.today(), start)
                dt_end = datetime.combine(datetime.today(), end)
                if dt_end <= dt_start: dt_end = dt_start + timedelta(hours=1)
                duration = int((dt_end - dt_start).total_seconds()//60)
                rows.append({"day": day,
                             "start_time": start.strftime("%H:%M"),
                             "end_time": end.strftime("%H:%M"),
                             "label": parsed["label"].capitalize(),
                             "duration_mins": duration})
    return rows


if submitted:
    schedule_rows = build_schedule_dict(user_input)
    if not schedule_rows:
        st.warning(" No slots parsed. Please check your input format.")
    else:
        df = pd.DataFrame(schedule_rows)
        weekday_index = {d:i for i,d in enumerate(WEEKDAYS)}
        df["weekday_idx"] = df["day"].map(weekday_index)
        df["start_dt"] = pd.to_datetime(df["start_time"], format="%H:%M")
        df = df.sort_values(["weekday_idx","start_dt"]).drop(columns=["weekday_idx","start_dt"])
        
        
        st.subheader(" Formal Weekly Timetable")

        
        def fmt(t):
            h,m = map(int, t.split(":"))
            return datetime(2000,1,1,h,m).strftime("%I:%M %p")

        df["Time"] = df["start_time"].apply(fmt) + " – " + df["end_time"].apply(fmt)
        df_display = df[["day","Time","label"]]

        html_table = "<table style='border-collapse:collapse;width:100%;font-size:15px;'>"
        html_table += "<tr style='background-color:#f2f2f2;'><th style='border:1px solid #ccc;padding:8px;'>Day</th><th style='border:1px solid #ccc;padding:8px;'>Time</th><th style='border:1px solid #ccc;padding:8px;'>Activity / Type</th></tr>"

        for _, r in df_display.iterrows():
            color = "#e7f3fe" if "Class" in r["label"] else "#d4edda" if "Lab" in r["label"] else "#f8f9fa"
            html_table += f"<tr style='background-color:{color};'><td style='border:1px solid #ccc;padding:8px;'>{r['day']}</td><td style='border:1px solid #ccc;padding:8px;'>{r['Time']}</td><td style='border:1px solid #ccc;padding:8px;'>{r['label']}</td></tr>"

        html_table += "</table>"
        st.markdown(html_table, unsafe_allow_html=True)

        
        st.subheader(" Weekly Grid View")
        grid_df = df.copy()
        grid_df["slot"] = grid_df["start_time"] + " - " + grid_df["end_time"] + " (" + grid_df["label"] + ")"
        pivot = grid_df.pivot_table(index="slot", columns="day", values="label", aggfunc="first", fill_value="")
        st.dataframe(pivot)

        
        csv = df.to_csv(index=False).encode("utf-8")
        st.download_button("Download Timetable (CSV)", data=csv, file_name="timetable.csv", mime="text/csv")

        
        tz = pytz.timezone(TIMEZONE)
        cal = Calendar()
        today = datetime.now(tz).date()
        def next_date_for_weekday(i):
            delta = (i - today.weekday() + 7) % 7
            return today if delta==0 else today+timedelta(days=delta)
        for _, row in df.iterrows():
            wd = WEEKDAYS.index(row["day"])
            first_date = next_date_for_weekday(wd)
            start_h,start_m = map(int,row["start_time"].split(":"))
            duration = timedelta(minutes=row["duration_mins"])
            for w in range(WEEKS_FOR_ICS):
                ev_date = first_date + timedelta(weeks=w)
                ev = Event()
                ev.name = f"{row['label']} - {row['day']}"
                ev.begin = tz.localize(datetime.combine(ev_date, time(start_h, start_m)))
                ev.duration = duration
                ev.description = f"{row['label']} on {row['day']} {row['start_time']}-{row['end_time']}"
                cal.events.add(ev)
        ics_text = cal.serialize()

        st.download_button(" Download Calendar File (.ics)", data=ics_text, file_name="timetable.ics", mime="text/calendar")

        st.success(" Timetable generated successfully!")
else:
    st.info("Edit the schedule and click **Generate Timetable** to view your formatted table.")
