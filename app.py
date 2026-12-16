from __future__ import annotations
import base64
import csv
import html
import io
import json
from collections import defaultdict
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from edgebreaker.ui_data import (
    DIFFICULTY_LABEL,
    filter_records,
    make_view_records,
    problem_rollup,
    cohort_problem_rates,
)

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / 'data' / 'results' / 'results.json'
PROMPTS = ROOT / 'data' / 'results' / 'prompts.json'

st.set_page_config(
    page_title='Edge-Case Breaker · Code Lab',
    page_icon='🧪',
    layout='wide',
    initial_sidebar_state='collapsed',
)

st.markdown(
    """
    <style>
      :root {
        --bg: #080d12; --panel: #101820; --panel-2: #131f28;
        --line: #263844; --text: #e8f0f4; --muted: #9cafba;
        --cyan: #42e5cf; --red: #ff667d; --amber: #ffc45c;
      }
      .stApp { background: radial-gradient(circle at 8% 0%, #12232c 0, var(--bg) 38%); color: var(--text); }
      [data-testid="stHeader"] { background: rgba(8,13,18,.92); }
      [data-testid="stAppViewContainer"] { background: transparent; }
      .block-container { max-width: 1480px; padding: 1.2rem clamp(.8rem, 2.5vw, 2.5rem) 3rem; }
      html, body, [class*="css"] { font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }
      h1, h2, h3 { color: var(--text); letter-spacing: -.02em; }
      p, label, .stMarkdown { color: var(--text); }
      code, pre, [data-testid="stCode"] { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace !important; }
      [data-testid="stMetric"] { background: var(--panel); border: 1px solid var(--line); border-radius: 16px; padding: .8rem 1rem; }
      [data-testid="stMetricLabel"] { color: var(--muted) !important; }
      [data-testid="stMetricValue"] { color: var(--cyan) !important; }
      [data-testid="stVerticalBlockBorderWrapper"] > div { border-color: var(--line) !important; }
      [data-testid="stExpander"] { border: 1px solid var(--line); border-radius: 14px; background: rgba(16,24,32,.78); }
      .stButton > button, .stDownloadButton > button { border-radius: 12px; border: 1px solid #33746f; background: #102a2d; color: var(--cyan); min-height: 42px; font-weight: 650; }
      .stButton > button:hover, .stDownloadButton > button:hover { border-color: var(--cyan); color: #fff; }
      [data-testid="stDataFrame"] { border: 1px solid var(--line); border-radius: 12px; overflow: hidden; }
      [data-baseweb="select"] > div, [data-baseweb="input"] > div, [data-testid="stTextInput"] input { border-radius: 10px; background: #101820; color: var(--text); border-color: var(--line); }
      [data-baseweb="tag"] { background: #123a3d !important; border: 1px solid #33746f !important; color: var(--cyan) !important; }
      [data-baseweb="tag"] span { color: var(--cyan) !important; }
      [data-baseweb="tag"] svg { fill: var(--cyan) !important; }
      input, textarea { background: #101820 !important; color: var(--text) !important; }
      [data-baseweb="select"] [role="option"] { background: #101820; color: var(--text); }
      .hero { padding: clamp(1rem, 3vw, 2rem); border: 1px solid #285b5b; border-radius: 22px; background: linear-gradient(120deg, rgba(18,47,52,.94), rgba(13,23,31,.94) 65%); margin: .4rem 0 1rem; box-shadow: 0 14px 40px rgba(0,0,0,.20); }
      .hero-kicker { color: var(--cyan); font: 700 .76rem ui-monospace, monospace; text-transform: uppercase; letter-spacing: .16em; }
      .hero-title { font-size: clamp(1.5rem, 4vw, 2.5rem); line-height: 1.15; font-weight: 760; margin: .55rem 0 .5rem; color: #f4fbff; }
      .hero-sub { color: #b5c6cf; font-size: .97rem; }
      .eyebrow { color: var(--cyan); font: 700 .74rem ui-monospace, monospace; letter-spacing: .13em; text-transform: uppercase; }
      .soft-card { border: 1px solid var(--line); background: linear-gradient(145deg, var(--panel-2), var(--panel)); border-radius: 16px; padding: 1rem 1.1rem; }
      .warning-card { border-color: #785a2a; background: rgba(53,39,18,.55); border-radius: 14px; padding: .8rem 1rem; color: #ffe2a3; }
      .pass-text { color: var(--cyan); font-weight: 700; }
      .fail-text { color: var(--red); font-weight: 700; }
      .warn-text { color: var(--amber); font-weight: 700; }
      .small-muted { color: var(--muted); font-size: .88rem; }
      .section-gap { height: .5rem; }
      a { color: var(--cyan) !important; }
      @media (max-width: 720px) {
        .block-container { padding-left: .75rem; padding-right: .75rem; }
        .hero { border-radius: 16px; }
        [data-testid="stMetric"] { padding: .65rem .7rem; }
      }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(show_spinner=False)
def load_precomputed_data():
    if not RESULTS.exists():
        raise FileNotFoundError(f'Missing results file: {RESULTS}')
    if not PROMPTS.exists():
        raise FileNotFoundError(f'Missing prompts file: {PROMPTS}')
    with RESULTS.open(encoding='utf-8') as f:
        report = json.load(f)
    with PROMPTS.open(encoding='utf-8') as f:
        prompts = json.load(f)
    records = make_view_records(report, prompts)
    return report, prompts, records


def safe_csv(rows: list[dict], columns: list[str]) -> bytes:
    buffer = io.StringIO(newline='')
    writer = csv.DictWriter(buffer, fieldnames=columns, extrasaction='ignore')
    writer.writeheader()
    for row in rows:
        flattened = dict(row)
        if isinstance(flattened.get('failure_categories'), list):
            flattened['failure_categories'] = ', '.join(flattened['failure_categories'])
        writer.writerow(flattened)
    return buffer.getvalue().encode('utf-8-sig')


def make_one_page_pdf(report: dict) -> bytes:
    """Create a single-page, text-only PDF summary from precomputed report values."""
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import letter
        from reportlab.pdfgen import canvas
    except ImportError as exc:
        raise RuntimeError('PDF support needs reportlab; install requirements.txt') from exc

    models = report.get('models', [])
    base_pass = sum(int(m.get('sample_pass', 0)) for m in models)
    edge_fail = sum(int(m.get('generated_fail', 0)) for m in models)
    rate = edge_fail / base_pass if base_pass else 0
    hand = report.get('metadata', {}).get('hand_check', {})
    out = io.BytesIO()
    page = canvas.Canvas(out, pagesize=letter)
    width, height = letter
    page.setFillColor(colors.HexColor('#080d12'))
    page.rect(0, 0, width, height, fill=1, stroke=0)
    page.setFillColor(colors.HexColor('#42e5cf'))
    page.setFont('Courier-Bold', 10)
    page.drawString(42, height - 48, 'EDGE-CASE BREAKER  /  CODE LAB REPORT')
    page.setFillColor(colors.white)
    page.setFont('Helvetica-Bold', 22)
    page.drawString(42, height - 82, f'{rate:.1%} of base-pass solutions failed edge probes')
    page.setFillColor(colors.HexColor('#b7c8d1'))
    page.setFont('Helvetica', 10)
    page.drawString(42, height - 103, f'{edge_fail:,} / {base_pass:,} solutions; {len(report.get("evaluations", [])):,} published samples tested')
    y = height - 145
    page.setFillColor(colors.HexColor('#42e5cf'))
    page.setFont('Helvetica-Bold', 12)
    page.drawString(42, y, 'Artifact results')
    y -= 22
    page.setFont('Helvetica-Bold', 9)
    page.setFillColor(colors.HexColor('#d7e4e9'))
    page.drawString(42, y, 'Artifact')
    page.drawString(300, y, 'Base pass')
    page.drawString(390, y, 'Edge fail / base pass')
    y -= 16
    page.setFont('Helvetica', 9)
    for m in models:
        page.setFillColor(colors.HexColor('#e8f0f4'))
        page.drawString(42, y, str(m.get('display', m.get('model_name', 'Model')))[:42])
        page.drawString(300, y, str(m.get('sample_pass', 0)))
        page.drawString(390, y, f"{m.get('generated_fail', 0)} / {m.get('sample_pass', 0)}")
        y -= 17
    y -= 8
    page.setFillColor(colors.HexColor('#42e5cf'))
    page.setFont('Helvetica-Bold', 12)
    page.drawString(42, y, 'What caught failures')
    y -= 19
    pooled = defaultdict(lambda: [0, 0])
    for item in report.get('category_stats', []):
        pooled[item['category']][0] += int(item.get('failures', 0))
        pooled[item['category']][1] += int(item.get('eligible', 0))
    top = sorted(pooled.items(), key=lambda kv: (-kv[1][0], kv[0]))[:5]
    page.setFont('Helvetica', 9)
    page.setFillColor(colors.HexColor('#e8f0f4'))
    for category, (failures, eligible) in top:
        category_rate = failures / eligible if eligible else 0
        page.drawString(48, y, f'• {category}: {failures}/{eligible} ({category_rate:.1%})')
        y -= 15
    y -= 5
    page.setFillColor(colors.HexColor('#ffc45c'))
    page.setFont('Helvetica-Bold', 10)
    page.drawString(42, y, f"Hand-check: {hand.get('checked', 0)} cases · {hand.get('checker_errors', 0)} checker errors")
    y -= 22
    page.setFillColor(colors.HexColor('#b7c8d1'))
    page.setFont('Helvetica', 8.5)
    notes = [
        'Scope: 40 selected HumanEval tasks and the included published completion artifacts/settings only.',
        'Sample artifacts are EvalPlus v0.1.0; references/base tests are EvalPlus HumanEval+ v0.1.10.',
        'Versions absent from publisher metadata remain unspecified. This is not a general model-quality claim.',
        'Source: https://github.com/evalplus/evalplus · https://github.com/evalplus/humanevalplus_release',
    ]
    for line in notes:
        page.drawString(42, y, line[:115])
        y -= 13
    page.showPage()
    page.save()
    return out.getvalue()


def category_cohort_rows(records, failures, report):
    unavailable = report.get('metadata', {}).get('unavailable_categories_by_problem', {})
    failed_lookup = defaultdict(set)
    for failure in failures:
        failed_lookup[failure['evaluation_id']].add(failure['category'])

    grouped = defaultdict(lambda: {'eligible': 0, 'failures': 0})
    categories = report.get('metadata', {}).get('edge_categories', [])
    for row in records:
        if not row.get('sample_pass'):
            continue
        not_available = set(unavailable.get(row['task_id'], []))
        for category in categories:
            if category in not_available:
                continue
            key = (category, row['model_key'], row['cohort'])
            grouped[key]['eligible'] += 1
            if category in failed_lookup.get(row['evaluation_id'], set()):
                grouped[key]['failures'] += 1

    result = []
    for (category, model_key, cohort), counts in grouped.items():
        if counts['eligible']:
            result.append({
                'dimension': category, 'model_key': model_key, 'cohort': cohort,
                'eligible': counts['eligible'], 'failures': counts['failures'],
                'rate': counts['failures'] / counts['eligible'],
            })
    return result


def model_cohort_rows(records):
    grouped = defaultdict(lambda: {'eligible': 0, 'failures': 0})
    for row in records:
        if not row.get('sample_pass'):
            continue
        key = (row['model_key'], row['cohort'])
        grouped[key]['eligible'] += 1
        grouped[key]['failures'] += int(bool(row.get('edge_fail')))
    return [
        {'dimension': model, 'model_key': model, 'cohort': cohort,
         'eligible': value['eligible'], 'failures': value['failures'],
         'rate': value['failures'] / value['eligible'] if value['eligible'] else 0.0}
        for (model, cohort), value in grouped.items()
    ]


def summarize_cohorts(cohort_rows, labels, dimension_name):
    grouped = defaultdict(list)
    for row in cohort_rows:
        grouped[(row['dimension'], row['model_key'])].append(row)
    summary = []
    for (dimension, model_key), rows in grouped.items():
        eligible = sum(r['eligible'] for r in rows)
        failures_count = sum(r['failures'] for r in rows)
        rates = [r['rate'] for r in rows]
        summary.append({
            dimension_name: labels.get(dimension, dimension),
            'model_key': model_key,
            'rate': failures_count / eligible if eligible else 0.0,
            'low': min(rates) if rates else 0.0,
            'high': max(rates) if rates else 0.0,
            'runs': len(rows),
            'eligible': eligible,
            'failures': failures_count,
        })
    return summary


def bar_with_variation(data, x_field, x_title, *, horizontal=False, height=380):
    if not data:
        return None
    df = pd.DataFrame(data)
    tooltip = [
        alt.Tooltip(f'{x_field}:N', title=x_title),
        alt.Tooltip('rate:Q', title='Pooled failure rate', format='.1%'),
        alt.Tooltip('failures:Q', title='Failures'),
        alt.Tooltip('eligible:Q', title='Eligible probes / base-pass solutions'),
        alt.Tooltip('runs:Q', title='Cohorts represented'),
        alt.Tooltip('low:Q', title='Lowest cohort rate', format='.1%'),
        alt.Tooltip('high:Q', title='Highest cohort rate', format='.1%'),
    ]
    if horizontal:
        bars = alt.Chart(df).mark_bar(cornerRadiusEnd=4).encode(
            x=alt.X('rate:Q', title='Failure rate among base-pass solutions', axis=alt.Axis(format='%')),
            y=alt.Y(f'{x_field}:N', title=x_title, sort='-x'),
            color=alt.Color('model_key:N', title='Model', scale=alt.Scale(scheme='tableau10')),
            yOffset=alt.YOffset('model_key:N'),
            tooltip=tooltip,
        )
        variation = alt.Chart(df).mark_rule(strokeWidth=2, opacity=.85).encode(
            x=alt.X('low:Q'), x2=alt.X2('high:Q'),
            y=alt.Y(f'{x_field}:N'), yOffset=alt.YOffset('model_key:N'),
            color=alt.Color('model_key:N', legend=None),
        )
    else:
        bars = alt.Chart(df).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
            x=alt.X(f'{x_field}:N', title=x_title, axis=alt.Axis(labelAngle=-28)),
            xOffset=alt.XOffset('model_key:N'),
            y=alt.Y('rate:Q', title='Failure rate among eligible probes', axis=alt.Axis(format='%')),
            color=alt.Color('model_key:N', title='Model', scale=alt.Scale(scheme='tableau10')),
            tooltip=tooltip,
        )
        variation = alt.Chart(df).mark_rule(strokeWidth=2, opacity=.85).encode(
            x=alt.X(f'{x_field}:N'), xOffset=alt.XOffset('model_key:N'),
            y=alt.Y('low:Q'), y2=alt.Y2('high:Q'),
            color=alt.Color('model_key:N', legend=None),
        )
    return (bars + variation).properties(height=height).configure_view(stroke=None).configure_axis(
        labelColor='#d5e2e8', titleColor='#d5e2e8', gridColor='#263844'
    ).configure_legend(labelColor='#d5e2e8', titleColor='#d5e2e8')


def copy_input_control(value, key):
    raw = json.dumps(value, ensure_ascii=False, indent=2)
    encoded = base64.b64encode(raw.encode('utf-8')).decode('ascii')
    button_id = f'copy-{key}'
    status_id = f'status-{key}'
    st.html(
        f"""
        <div style="font-family:system-ui,sans-serif;display:flex;gap:10px;align-items:center;min-height:48px">
          <button id="{button_id}" style="background:#102a2d;color:#42e5cf;border:1px solid #33746f;border-radius:10px;padding:9px 14px;font-weight:700;cursor:pointer">Copy input</button>
          <span id="{status_id}" style="color:#9cafba;font-size:13px"></span>
        </div>
        <script>
          const b=document.getElementById('{button_id}');
          b.addEventListener('click', async () => {{
            const bytes=Uint8Array.from(atob('{encoded}'), c => c.charCodeAt(0));
            const text=new TextDecoder().decode(bytes);
            try {{ await navigator.clipboard.writeText(text); document.getElementById('{status_id}').textContent='Copied'; }}
            catch(e) {{ document.getElementById('{status_id}').textContent='Clipboard unavailable here; select the JSON below.'; }}
          }});
        </script>
        """,
        unsafe_allow_javascript=True,
    )


def filters_apply(records, query, type_values, model_values, category_values, pass_fail, difficulty):
    return filter_records(
        records,
        search=query,
        problem_types=set(type_values) if type_values else None,
        model_keys=set(model_values) if model_values else None,
        categories=set(category_values) if category_values else None,
        pass_fail=pass_fail,
        difficulties=None if difficulty == 'All' else {DIFFICULTY_LABEL},
    )


results_error: str | None = None
try:
    report, prompts, all_records = load_precomputed_data()
except FileNotFoundError as exc:
    results_error = str(exc)
    report, prompts, all_records = {}, {}, []
except (json.JSONDecodeError, KeyError, TypeError) as exc:
    st.error(f"The saved report could not be read: {type(exc).__name__}: {exc}")
    st.info('Check `data/results/results.json` and `data/results/prompts.json`, then rerun the evaluation if needed.')
    st.stop()

models = report.get('models', [])
model_labels = {m['key']: m['display'] for m in models}
model_stats = {m['key']: m for m in models}
failures = report.get('failures', [])
all_categories = report.get('metadata', {}).get('edge_categories', [])
hand_check = report.get('metadata', {}).get('hand_check', {})
base_pass_count = sum(int(bool(row.get('sample_pass'))) for row in all_records)
edge_fail_solution_count = sum(int(bool(row.get('edge_fail'))) for row in all_records)
headline_rate = edge_fail_solution_count / base_pass_count if base_pass_count else 0.0

st.markdown('<div class="eyebrow">EC//B · edge-case audit lab</div>', unsafe_allow_html=True)
if results_error:
    st.markdown(
        """
        <div class="hero">
          <div class="hero-kicker">Browser test mode ready · benchmark results pending</div>
          <div class="hero-title">Edge-Case Breaker · Code Lab</div>
          <div class="hero-sub">The client-side Python runner works now with the bundled Pyodide runtime. Precomputed EvalPlus benchmark results have not been generated yet.</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(
        f"<div class='warning-card'><span class='warn-text'>Benchmark results unavailable</span><br>"
        f"{html.escape(results_error)} — run <code>python scripts/fetch_artifacts.py</code> and <code>./run.sh</code> to populate <code>data/results/</code>.</div>",
        unsafe_allow_html=True,
    )
else:
    st.markdown(
        f"""
        <div class="hero">
          <div class="hero-kicker">Main result · conditional on passing every base input</div>
          <div class="hero-title">{headline_rate:.1%} of sample-passing solutions failed on generated cases</div>
          <div class="hero-sub">{edge_fail_solution_count:,} of {base_pass_count:,} base-pass published solutions · {len(all_records):,} candidate samples evaluated · 40 selected tasks</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    note_col, metric_a, metric_b, metric_c = st.columns([2.2, 1, 1, 1])
    with note_col:
        st.markdown(
            f"<div class='warning-card'><span class='warn-text'>Trust check</span><br>"
            f"{hand_check.get('checked', 0)} failures hand-checked · "
            f"{hand_check.get('checker_errors', 0)} checker errors. Results apply only to these selected problems and disclosed artifact settings.</div>",
            unsafe_allow_html=True,
        )
    metric_a.metric('Problems', len(prompts))
    metric_b.metric('Published samples', len(all_records))
    metric_c.metric('Edge-failing solutions', edge_fail_solution_count)

st.markdown(
    '<div class="small-muted">The app reads precomputed result files only. It displays published source code as text; no candidate code runs in this interface.</div>',
    unsafe_allow_html=True,
)

test_tab, explore_tab, about_tab = st.tabs(['▶  Test my code', '⌕  Explore results', 'ⓘ  About & sources'])

with test_tab:
    st.markdown(
        """
        ### Run your own edge-case checks

        Paste a Python function in the isolated browser tool, choose a built-in example, or add a simple trusted reference. The function, reference, and results stay in your browser; this benchmark app never receives them.

        The first run loads the bundled Pyodide WebAssembly runtime from this app. Generated cases are tested in a disposable browser worker with execution and memory limits. No candidate or reference code is executed on, or transmitted to, this app's server.
        """
    )
    st.iframe(ROOT / 'static' / 'browser_lab.html', height=1450, alt='Client-side Python test tool')
    st.caption('The editor runs inside this page; nothing is submitted to the Streamlit app. Explore and About continue to use the saved benchmark data.')

with explore_tab:
    if results_error:
        st.info(
            "Precomputed benchmark results are not available yet. "
            "Download the four EvalPlus v0.1.0 completion archives into `data/raw/` "
            "(`python scripts/fetch_artifacts.py`) and run `./run.sh` to generate `data/results/`."
        )
    else:
        st.subheader('Search and filter')
        st.caption('Filters combine. Difficulty is marked “not rated” because the upstream benchmark does not publish difficulty labels.')
        query = st.text_input('Search problems', placeholder='Try “rolling maximum”, “parentheses”, or a function name')

        all_types = sorted({row['problem_type'] for row in all_records})
        filter_1, filter_2, filter_3 = st.columns(3)
        with filter_1:
            chosen_types = st.multiselect('Problem type', all_types, placeholder='All types')
        with filter_2:
            chosen_models = st.multiselect(
                'Model / artifact', list(model_labels), default=list(model_labels),
                format_func=lambda value: model_labels.get(value, value),
            )
        with filter_3:
            chosen_categories = st.multiselect('Edge-case category', all_categories, placeholder='All categories')

        filter_4, filter_5, filter_6 = st.columns([1.2, 1, 1.4])
        with filter_4:
            pass_fail = st.selectbox(
                'Pass / fail',
                ['All', 'Passed samples', 'Failed samples', 'Failed generated cases', 'No generated failures'],
            )
        with filter_5:
            difficulty = st.selectbox('Difficulty', ['All', DIFFICULTY_LABEL])
        with filter_6:
            sort_order = st.selectbox('Problem sort', ['Highest failure rate first', 'Lowest failure rate first'])

        visible_records = filters_apply(
            all_records, query, chosen_types, chosen_models, chosen_categories, pass_fail, difficulty
        )
        # Rates are calculated over base-pass solutions with the search/type/model
        # filters, independent of the pass/fail view selection and category spotlight.
        rate_records = filters_apply(
            all_records, query, chosen_types, chosen_models, [], 'All', difficulty
        )
        rollups = problem_rollup(rate_records)
        reverse_sort = sort_order == 'Lowest failure rate first'
        rollups.sort(key=lambda item: (item['failure_rate'], item['name']), reverse=reverse_sort)

        count_a, count_b, _ = st.columns([1, 1, 2])
        count_a.metric('Matching candidate records', len(visible_records))
        count_b.metric('Base-pass in this view', sum(bool(r.get('sample_pass')) for r in visible_records))

        st.markdown('### Problem failure rates')
        if rollups:
            rollup_frame = pd.DataFrame([
                {
                    'Problem': f"{r['task_id']} · {r['name']}",
                    'Type': r['problem_type'],
                    'Solutions tested': r['tested'],
                    'Passed samples': r['sample_pass'],
                    'Edge failures': r['edge_fail'],
                    'Failure rate among sample-pass solutions': r['failure_rate'],
                }
                for r in rollups
            ])
            st.dataframe(
                rollup_frame,
                hide_index=True,
                width='stretch',
                column_config={
                    'Failure rate among sample-pass solutions': st.column_config.ProgressColumn(
                        'Failure rate among sample-pass solutions', format='%.1%%', min_value=0, max_value=1
                    )
                },
            )
        else:
            st.info('No problems match the current search and type/model filters.')

        st.markdown('### Failure-rate charts')
        st.caption('Rates are conditional on passing base inputs. Bars pool the selected cohorts; whiskers show the lowest–highest cohort rate. Hover for eligible counts and cohort count. These charts honor search, problem-type, and model filters; pass/fail and category selections spotlight the detail list below.')

        chart_base = rate_records
        failure_ids = defaultdict(set)
        for failure in failures:
            failure_ids[failure['evaluation_id']].add(failure['category'])

        category_rows = category_cohort_rows(chart_base, failures, report)
        category_labels = {category: category.replace('_', ' ') for category in all_categories}
        category_summary = summarize_cohorts(category_rows, category_labels, 'category')
        if category_summary:
            st.markdown('#### By edge-case category')
            category_chart = bar_with_variation(category_summary, 'category', 'Edge-case category', height=390)
            if category_chart is not None:
                st.altair_chart(category_chart, width='stretch')
                st.dataframe(pd.DataFrame([
                    {'Category': r['category'], 'Failures / eligible': f"{r['failures']}/{r['eligible']}",
                     'Pooled rate': r['rate'], 'Cohorts represented': r['runs'],
                     'Cohort range': f"{r['low']:.1%}–{r['high']:.1%}"}
                    for r in category_summary
                ]), hide_index=True, width='stretch')

        problem_cohorts = cohort_problem_rates(chart_base)
        problem_labels = {r['task_id']: f"{r['name']} · {r['task_id']}" for r in rollups}
        problem_summary = summarize_cohorts(problem_cohorts, problem_labels, 'problem')
        if problem_summary:
            st.markdown('#### By problem')
            # Keep all selected tasks; the chart scrolls vertically for mobile-sized screens.
            problem_chart = bar_with_variation(problem_summary, 'problem', 'Problem', horizontal=True,
                                               height=max(430, min(1050, 24 * len(problem_summary))))
            if problem_chart is not None:
                st.altair_chart(problem_chart, width='stretch')
                with st.expander('Problem chart counts and run ranges'):
                    st.dataframe(pd.DataFrame([
                        {'Problem': r['problem'], 'Model key': r['model_key'], 'Failures / eligible': f"{r['failures']}/{r['eligible']}",
                         'Pooled rate': r['rate'], 'Cohorts represented': r['runs'],
                         'Cohort range': f"{r['low']:.1%}–{r['high']:.1%}"}
                        for r in problem_summary
                    ]), hide_index=True, width='stretch')

        model_rows = model_cohort_rows(chart_base)
        model_names = {key: model_labels.get(key, key) for key in model_labels}
        model_summary = summarize_cohorts(model_rows, model_names, 'model')
        if model_summary:
            st.markdown('#### By model / artifact')
            model_chart = bar_with_variation(model_summary, 'model', 'Model / artifact', height=300)
            if model_chart is not None:
                st.altair_chart(model_chart, width='stretch')
                st.dataframe(pd.DataFrame([
                    {'Model / artifact': r['model'], 'Failures / eligible': f"{r['failures']}/{r['eligible']}",
                     'Pooled rate': r['rate'], 'Cohorts represented': r['runs'],
                     'Cohort range': f"{r['low']:.1%}–{r['high']:.1%}"}
                    for r in model_summary
                ]), hide_index=True, width='stretch')

        st.markdown('### Candidate results')
        if not visible_records:
            st.info('Nothing matches these filters. Try clearing a category or broadening the search.')
        else:
            candidate_frame = pd.DataFrame([
                {
                    'Problem': f"{r['problem']} · {r['task_id']}",
                    'Type': r['problem_type'],
                    'Model': r['model'],
                    'Cohort': r['cohort'],
                    'Sample tests': 'PASS' if r.get('sample_pass') else 'FAIL',
                    'Generated cases': 'FAIL' if r.get('edge_fail') else ('PASS' if r.get('sample_pass') else '—'),
                    'Failure categories': ', '.join(r['failure_categories']) or '—',
                    'Published sample ID': r['published_sample_id'],
                }
                for r in visible_records
            ])
            st.dataframe(candidate_frame, hide_index=True, width='stretch', height=350)

        visible_ids = {r['evaluation_id'] for r in visible_records}
        visible_failures = [
            failure for failure in failures
            if failure['evaluation_id'] in visible_ids
            and (not chosen_categories or failure['category'] in chosen_categories)
        ]

        st.markdown('### Failure detail')
        if not visible_failures:
            st.info('No failure examples match the current filters. Choose “All” or “Failed generated cases” to inspect an example.')
        else:
            failed_problems = sorted({f['task_id'] for f in visible_failures})
            problem_lookup = {f['task_id']: f['problem'] for f in visible_failures}
            selected_problem = st.selectbox(
                'Problem with a matching failure', failed_problems,
                format_func=lambda key: f"{problem_lookup[key]} · {key}",
            )
            cases_for_problem = [f for f in visible_failures if f['task_id'] == selected_problem]
            case_labels = [
                f"{f['model']} · {f['cohort']} · sample {f['published_sample_id']} · {f['category']} · {f['failure_kind']}"
                for f in cases_for_problem
            ]
            selected_case_index = st.selectbox('Failure example', range(len(cases_for_problem)),
                                               format_func=lambda index: case_labels[index])
            item = cases_for_problem[selected_case_index]

            st.markdown(f"#### {html.escape(item['problem'])} <span class='small-muted'>· {item['task_id']}</span>", unsafe_allow_html=True)
            st.caption(f"{item['model']} · {item['model_version']} · {item['artifact']} · temperature {item['temperature']} · top-p {item.get('top_p')}")
            st.markdown(
                f"<div class='soft-card'><span class='fail-text'>FAIL</span> &nbsp;"
                f"Edge category: <b>{html.escape(item['category'].replace('_', ' '))}</b> &nbsp;"
                f"Type: <b>{html.escape(item['failure_kind'])}</b> &nbsp;"
                f"Shrink attempts: {item['shrink_attempts']}</div>", unsafe_allow_html=True
            )
            col_input, col_out = st.columns([1, 1])
            with col_input:
                st.markdown('**Smallest failing input found**')
                st.code(json.dumps(item['minimized_input'], ensure_ascii=False, indent=2), language='json')
                copy_input_control(item['minimized_input'], f"{selected_case_index}-{item['published_sample_id']}")
                with st.expander('Original category-triggering input'):
                    st.code(json.dumps(item['original_input'], ensure_ascii=False, indent=2), language='json')
            with col_out:
                expected_col, actual_col = st.columns(2)
                with expected_col:
                    st.markdown('<span class="pass-text">Expected</span>', unsafe_allow_html=True)
                    st.code(json.dumps(item['expected_output'], ensure_ascii=False, indent=2), language='json')
                with actual_col:
                    st.markdown('<span class="fail-text">Actual</span>', unsafe_allow_html=True)
                    st.code(json.dumps(item['actual_output'], ensure_ascii=False, indent=2), language='json')

            st.markdown('**Published solution (display only; never executed here)**')
            st.code(item['solution'], language='python', line_numbers=True)
            with st.expander('Compare two solutions side by side'):
                unique_cases = {}
                for failure in cases_for_problem:
                    unique_cases.setdefault(failure['evaluation_id'], failure)
                compare_options = list(unique_cases.values())
                if len(compare_options) < 2:
                    st.info('This problem has fewer than two distinct failure solutions under the current filters.')
                else:
                    compare_labels = [
                        f"{f['model']} · {f['cohort']} · sample {f['published_sample_id']}"
                        for f in compare_options
                    ]
                    compare_left, compare_right = st.columns(2)
                    with compare_left:
                        left_index = st.selectbox('Solution A', range(len(compare_options)),
                                                  format_func=lambda i: compare_labels[i], key='compare-left')
                    with compare_right:
                        right_index = st.selectbox('Solution B', range(len(compare_options)), index=1,
                                                   format_func=lambda i: compare_labels[i], key='compare-right')
                    if left_index == right_index:
                        st.warning('Choose two different published solutions to compare.')
                    else:
                        code_left, code_right = st.columns(2)
                        with code_left:
                            st.caption(compare_labels[left_index])
                            st.code(compare_options[left_index]['solution'], language='python')
                        with code_right:
                            st.caption(compare_labels[right_index])
                            st.code(compare_options[right_index]['solution'], language='python')

        st.markdown('### Export')
        eval_columns = [
            'evaluation_id', 'task_id', 'problem', 'problem_type', 'difficulty', 'model_key', 'model',
            'model_version', 'artifact', 'artifact_url', 'temperature', 'top_p', 'published_sample_id',
            'cohort', 'sample_pass', 'base_failure_kind', 'generated_failures', 'edge_fail', 'failure_categories',
        ]
        failure_columns = [
            'evaluation_id', 'task_id', 'problem', 'model', 'model_version', 'cohort', 'published_sample_id',
            'category', 'initial_failure_kind', 'failure_kind', 'original_input', 'minimized_input',
            'expected_output', 'actual_output', 'shrink_attempts',
        ]
        download_a, download_b, download_c = st.columns(3)
        with download_a:
            st.download_button('Download candidate CSV', safe_csv(visible_records, eval_columns),
                               'edge-breaker-candidates.csv', 'text/csv', width='stretch')
        filtered_failure_rows = [f for f in visible_failures]
        with download_b:
            st.download_button('Download failure CSV', safe_csv(filtered_failure_rows, failure_columns),
                               'edge-breaker-failures.csv', 'text/csv', width='stretch')
        with download_c:
            try:
                pdf_bytes = make_one_page_pdf(report)
                st.download_button('Download one-page PDF', pdf_bytes, 'edge-breaker-summary.pdf',
                                   'application/pdf', width='stretch')
            except RuntimeError as exc:
                st.warning(str(exc))

with about_tab:
    st.subheader('About this audit')
    st.markdown(
        """
        **Question:** Among published AI-written solutions that pass the benchmark's base inputs, what share fail generated edge cases, and which categories catch them?

        This UI is a presentation layer over precomputed results. It does not regenerate cases, run the checker, or execute displayed solutions.
        Results apply **only** to the 40 selected HumanEval tasks, the included published artifacts, and the recorded settings—not to models in general.
        """
    )
    st.markdown('#### Data sources and version caveat')
    st.markdown(
        """
        - [EvalPlus pre-generated samples, release v0.1.0](https://github.com/evalplus/evalplus/releases/tag/v0.1.0)
        - [EvalPlus HumanEval+ problem/reference/test data, v0.1.10](https://github.com/evalplus/humanevalplus_release/releases/tag/v0.1.10)
        - [EvalPlus paper](https://arxiv.org/abs/2305.01210) · [HumanEval paper](https://arxiv.org/abs/2107.03374)

        **Version pairing:** completion artifacts are v0.1.0; references, contracts, and base inputs are v0.1.10. They are matched by task ID. Publisher-unspecified model revisions remain explicitly unspecified.
        """
    )
    st.markdown('#### Method')
    st.markdown(
        """
        1. Check the selected canonical references against independent bounded brute-force checkers.
        2. Require a completion to pass every base input before it enters the edge-case denominator.
        3. Compare outputs on deterministic category probes; count wrong outputs, crashes, and timeouts.
        4. Shrink caught inputs with a bounded reducer and retain original and minimized examples.
        5. Report results by category, problem, model, and fixed sample cohort.
        """
    )
    audit = report.get('metadata', {}).get('reference_audit', {})
    hand = report.get('metadata', {}).get('hand_check', {})
    st.markdown(
        f"<div class='warning-card'><b>Audit trail</b><br>"
        f"Reference checks: {audit.get('checked_cases', 0)} bounded cases · {audit.get('mismatches', 0)} disagreements.<br>"
        f"Hand checks: {hand.get('checked', 0)} failures · {hand.get('confirmed_candidate_failures', 0)} confirmed · "
        f"{hand.get('checker_errors', 0)} checker errors.</div>", unsafe_allow_html=True
    )
    st.markdown('#### Limitations')
    st.markdown(
        """
        - Only 40 selected benchmark tasks and this finite set of old public completions are measured.
        - Some model versions and generation metadata are not disclosed by the publisher.
        - The current dataset and the sample release differ in version; upstream contract fixes may affect comparison.
        - Edge probes are deterministic, contract-filtered, and incomplete; passing them is not proof of correctness.
        - The benchmark does not provide difficulty labels, so this UI marks difficulty as **not rated by source** instead of inventing levels.
        - The app displays code as text only. Candidate execution occurred in a separate sandbox during the earlier benchmark run.
        """
    )
    st.markdown('#### License')
    st.caption('Project code is MIT-licensed. Dataset and sample notices are bundled under data/benchmarks and data/raw.')
