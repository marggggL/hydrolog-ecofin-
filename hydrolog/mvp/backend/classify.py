"""
classify.py — HydroLog rule-based water-quality classifier.

WHAT THIS IS
------------
A transparent, rule-based ("if/else") screening function. It maps three
field-sensor readings — pH, TDS (total dissolved solids) and turbidity —
to a 0..100 water-quality index, a risk level and a likely contamination
source. There is NO machine learning here: every threshold below is a
fixed number a team member can read aloud, defend and adjust by hand.

WHAT THIS IS NOT
----------------
This is a PROTOTYPE SCREENING tool, not a laboratory method. HydroLog does
NOT directly detect microplastic. Turbidity and TDS are used only as PROXY
indicators of suspended-particle load and dissolved contamination — the
same runoff pathways (landfill leachate, agricultural film, wastewater)
that carry microplastic. A positive screening result must always be
confirmed by an accredited laboratory.

Reference ranges are informed by the WHO "Guidelines for Drinking-water
Quality" and ST RK / GOST drinking-water norms.
"""

# --- Reference thresholds (drinking-water oriented) -------------------------

PH_SAFE_RANGE = (6.5, 8.5)      # WHO acceptable range
PH_WARN_RANGE = (5.5, 9.5)      # outside this -> "danger"

TDS_SAFE_MAX = 600.0            # mg/L (ppm) — WHO: <600 good palatability
TDS_WARN_MAX = 1000.0           # mg/L — WHO: >1000 poor / not recommended

TURBIDITY_SAFE_MAX = 1.0        # NTU — WHO ideal
TURBIDITY_WARN_MAX = 5.0        # NTU — WHO acceptable upper limit

# Weight of each parameter in the overall index. Turbidity carries the most
# weight because it is our main proxy for suspended particulate load.
WEIGHTS = {"ph": 0.30, "tds": 0.30, "turbidity": 0.40}

# Score awarded to each status band.
BAND_SCORE = {"safe": 100, "warning": 55, "danger": 15}


def _grade_ph(ph):
    if PH_SAFE_RANGE[0] <= ph <= PH_SAFE_RANGE[1]:
        return "safe"
    if PH_WARN_RANGE[0] <= ph <= PH_WARN_RANGE[1]:
        return "warning"
    return "danger"


def _grade_tds(tds):
    if tds <= TDS_SAFE_MAX:
        return "safe"
    if tds <= TDS_WARN_MAX:
        return "warning"
    return "danger"


def _grade_turbidity(turbidity):
    if turbidity <= TURBIDITY_SAFE_MAX:
        return "safe"
    if turbidity <= TURBIDITY_WARN_MAX:
        return "warning"
    return "danger"


def _particle_load(turbidity):
    """Qualitative suspended-particle bucket derived from turbidity (proxy)."""
    if turbidity <= TURBIDITY_SAFE_MAX:
        return "low"
    if turbidity <= TURBIDITY_WARN_MAX:
        return "medium"
    return "high"


def _suggested_source(ph_status, tds_status, turb_status):
    if tds_status == "danger" and turb_status == "danger":
        return ("Высокая мутность и минерализация — вероятен сток с мусорного "
                "полигона или очистных сооружений.")
    if turb_status == "danger":
        return ("Высокая мутность — поверхностный сток после осадков, размыв "
                "почвы или сельхозплёнка.")
    if tds_status == "danger":
        return ("Повышенный TDS — промышленный сброс или природная высокая "
                "минерализация грунта.")
    if ph_status == "danger":
        return ("Сильное отклонение pH — кислотный или щелочной "
                "промышленный/агрохимический сток.")
    if "warning" in (ph_status, tds_status, turb_status):
        return ("Умеренное отклонение — возможен рассеянный "
                "сельскохозяйственный или бытовой сток.")
    return "Явный источник загрязнения по полевым показателям не выявлен."


def _recommendation(risk_level):
    return {
        "clean": "Показатели в норме. Рекомендуется плановый повторный замер.",
        "moderate": ("Отклонения по части показателей. Рекомендуется "
                     "лабораторная проверка, включая тест на микропластик."),
        "contaminated": ("Высокий риск. Не использовать для питья. Срочно "
                         "направить пробу в аккредитованную лабораторию."),
    }[risk_level]


def _confidence(scores):
    """Lower confidence when the three parameters disagree strongly."""
    spread = max(scores) - min(scores)
    if spread <= 45:
        return 0.8
    if spread <= 85:
        return 0.65
    return 0.5


def classify_reading(ph, tds, turbidity):
    """
    Classify a single HydroLog field reading.

    Parameters
    ----------
    ph : float          water pH, 0..14
    tds : float         total dissolved solids, mg/L (ppm)
    turbidity : float   turbidity, NTU

    Returns
    -------
    dict  (JSON-serialisable) — see README "API" section for the schema.
    """
    ph = float(ph)
    tds = float(tds)
    turbidity = float(turbidity)

    if not 0 <= ph <= 14:
        raise ValueError("pH must be between 0 and 14")
    if tds < 0 or turbidity < 0:
        raise ValueError("TDS and turbidity must be non-negative")

    ph_status = _grade_ph(ph)
    tds_status = _grade_tds(tds)
    turb_status = _grade_turbidity(turbidity)

    scores = {
        "ph": BAND_SCORE[ph_status],
        "tds": BAND_SCORE[tds_status],
        "turbidity": BAND_SCORE[turb_status],
    }
    quality_index = round(sum(scores[k] * WEIGHTS[k] for k in WEIGHTS))

    statuses = [ph_status, tds_status, turb_status]
    danger_count = statuses.count("danger")
    if quality_index < 50 or danger_count >= 2:
        risk_level = "contaminated"
    elif quality_index < 80 or "danger" in statuses or "warning" in statuses:
        risk_level = "moderate"
    else:
        risk_level = "clean"

    return {
        "quality_index": quality_index,
        "risk_level": risk_level,
        "parameters": {
            "ph": {"value": round(ph, 2), "unit": "", "status": ph_status},
            "tds": {"value": round(tds, 1), "unit": "ppm", "status": tds_status},
            "turbidity": {"value": round(turbidity, 2), "unit": "NTU",
                          "status": turb_status},
        },
        "particle_load": _particle_load(turbidity),
        "confidence": _confidence(list(scores.values())),
        "suggested_source": _suggested_source(ph_status, tds_status, turb_status),
        "recommendation": _recommendation(risk_level),
        "disclaimer": ("Скрининговая полевая оценка. Не лабораторный метод. "
                       "HydroLog не детектирует микропластик напрямую."),
    }


if __name__ == "__main__":
    # Manual smoke test — run `python classify.py`.
    import json
    for sample in [(7.2, 180, 0.4), (6.3, 720, 3.1), (4.6, 1450, 24.0)]:
        print(json.dumps(classify_reading(*sample), ensure_ascii=False, indent=2))
