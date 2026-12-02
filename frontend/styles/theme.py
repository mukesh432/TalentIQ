import streamlit as st
from frontend.styles.tokens import BREAKPOINTS, get_theme_tokens


def inject_theme_css(theme: str = "dark") -> None:
    """Inject TalentIQ's centralized CSS design-token system with Dark/Light & responsive support."""
    tokens = get_theme_tokens(theme)
    token_vars = "\n".join(f"            {k}: {v};" for k, v in tokens.items())
    bp_tablet = BREAKPOINTS["laptop"]
    bp_mobile = BREAKPOINTS["tablet"]

    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500;600&display=swap');

        /* ── Root Design Tokens ───────────────────────────────────── */
        :root {{
{token_vars}
        }}

        /* ── Base Typography & Overflow Protection ────────────────── */
        html, body, [class*="css"] {{
            font-family: var(--font-sans);
            -webkit-font-smoothing: antialiased;
            -moz-osx-font-smoothing: grayscale;
        }}

        .stApp {{
            background-color: var(--bg-primary) !important;
            color: var(--text-primary) !important;
            overflow-x: hidden !important;
            transition: background-color var(--transition-base), color var(--transition-fast);
        }}

        /* ── Top Header & Toolbar Theme Sync + Branding ───────────── */
        header[data-testid="stHeader"] {{
            background-color: var(--bg-primary) !important;
            border-bottom: 1px solid var(--border-color) !important;
            min-height: 3.5rem !important;
        }}
        header[data-testid="stHeader"] * {{
            color: var(--text-primary) !important;
        }}
        header[data-testid="stHeader"]::before {{
            content: "TalentIQ";
            position: absolute;
            top: 0.42rem;
            left: 4.5rem;
            font-family: var(--font-sans);
            font-size: 1.05rem;
            font-weight: 800;
            letter-spacing: -0.02em;
            color: var(--primary);
            pointer-events: none;
            white-space: nowrap;
            z-index: 1;
        }}
        header[data-testid="stHeader"]::after {{
            content: "AI-Based Interview Preparation Platform";
            position: absolute;
            top: 1.78rem;
            left: 4.5rem;
            font-family: var(--font-sans);
            font-size: 0.72rem;
            font-weight: 500;
            color: var(--text-muted);
            pointer-events: none;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
            max-width: calc(100vw - 11rem);
            z-index: 1;
        }}

        /* ── Dropdown Popovers & Audio Widgets ────────────────────── */
        [data-baseweb="popover"],
        [data-baseweb="menu"],
        ul[role="listbox"] {{
            background-color: var(--bg-surface) !important;
            color: var(--text-primary) !important;
            border: 1px solid var(--border-color) !important;
        }}
        li[role="option"] {{
            background-color: var(--bg-surface) !important;
            color: var(--text-primary) !important;
        }}
        li[role="option"]:hover,
        li[role="option"][aria-selected="true"] {{
            background-color: var(--nav-active-bg) !important;
            color: var(--text-primary) !important;
        }}
        [data-testid="stFileUploaderDropzone"] {{
            background-color: var(--bg-elevated) !important;
            color: var(--text-primary) !important;
            border-color: var(--border-strong) !important;
        }}
        audio {{
            width: 100%;
            border-radius: var(--radius-md);
        }}

        .main .block-container,
        [data-testid="stMainBlockContainer"],
        [data-testid="stAppViewBlockContainer"] {{
            padding-top: 4.5rem !important;
            padding-bottom: 1.5rem !important;
            max-width: 1320px;
        }}
        section.stMain,
        [data-testid="stAppViewContainer"] {{
            min-height: auto !important;
        }}
        [data-testid="stSidebarUserContent"] {{
            padding-bottom: 1rem !important;
        }}
        [data-testid="stIFrame"] {{
            margin-bottom: 0 !important;
        }}

        /* ── Accessible Focus States ──────────────────────────────── */
        button:focus-visible,
        input:focus-visible,
        textarea:focus-visible,
        select:focus-visible,
        [tabindex]:focus-visible {{
            outline: 2px solid var(--primary) !important;
            outline-offset: 2px !important;
            box-shadow: var(--focus-ring) !important;
        }}

        /* ── Reduced Motion Support ───────────────────────────────── */
        @media (prefers-reduced-motion: reduce) {{
            *, *::before, *::after {{
                animation-duration: 0.01ms !important;
                animation-iteration-count: 1 !important;
                transition-duration: 0.01ms !important;
                scroll-behavior: auto !important;
            }}
        }}

        /* ── Sidebar & Navigation ─────────────────────────────────── */
        section[data-testid="stSidebar"] {{
            background-color: var(--sidebar-bg) !important;
            border-right: 1px solid var(--border-color) !important;
        }}
        section[data-testid="stSidebar"] p,
        section[data-testid="stSidebar"] span,
        section[data-testid="stSidebar"] label,
        section[data-testid="stSidebar"] h1,
        section[data-testid="stSidebar"] h2,
        section[data-testid="stSidebar"] h3 {{
            color: var(--text-primary) !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] * {{
            color: var(--text-muted) !important;
        }}
        section[data-testid="stSidebar"] hr {{
            border-color: var(--border-color) !important;
            margin: 0.75rem 0 !important;
        }}

        /* Pill-style sidebar radio navigation */
        section[data-testid="stSidebar"] .stRadio > div {{
            gap: 0.28rem !important;
        }}
        section[data-testid="stSidebar"] .stRadio label {{
            padding: 0.52rem 0.85rem !important;
            border-radius: var(--radius-md) !important;
            border: 1px solid transparent !important;
            transition: background-color var(--transition-fast), border-color var(--transition-fast) !important;
            font-weight: 500 !important;
        }}
        section[data-testid="stSidebar"] .stRadio label:hover {{
            background-color: var(--nav-hover-bg) !important;
        }}
        section[data-testid="stSidebar"] .stRadio label:has(input:checked) {{
            background-color: var(--nav-active-bg) !important;
            border-color: var(--primary) !important;
            color: var(--primary) !important;
            font-weight: 600 !important;
        }}

        /* ── Headings & Prose ─────────────────────────────────────── */
        h1, h2, h3, h4, h5, h6 {{
            color: var(--text-primary) !important;
            letter-spacing: -0.02em;
            font-weight: 700;
        }}
        p, span, label {{
            color: var(--text-primary);
        }}
        .stCaption, [data-testid="stCaptionContainer"] * {{
            color: var(--text-muted) !important;
        }}
        code {{
            font-family: var(--font-mono) !important;
            background-color: var(--bg-elevated) !important;
            color: var(--secondary) !important;
            padding: 0.12rem 0.38rem;
            border-radius: 6px;
        }}

        /* ── Inputs & Textareas ───────────────────────────────────── */
        .stTextInput > div > div > input,
        .stTextArea > div > div > textarea,
        .stNumberInput > div > div > input {{
            background-color: var(--input-bg) !important;
            color: var(--input-text) !important;
            border: 1px solid var(--border-color) !important;
            border-radius: var(--radius-sm) !important;
            transition: border-color var(--transition-fast), box-shadow var(--transition-fast);
        }}
        .stTextInput > div > div > input::placeholder,
        .stTextArea > div > div > textarea::placeholder {{
            color: var(--text-muted) !important;
            opacity: 0.8;
        }}
        .stTextInput > div > div > input:focus,
        .stTextArea > div > div > textarea:focus,
        .stNumberInput > div > div > input:focus {{
            border-color: var(--primary) !important;
            box-shadow: var(--focus-ring) !important;
        }}

        /* ── Selectboxes & Dropdown Popovers ──────────────────────── */
        .stSelectbox > div[data-baseweb] > div,
        .stMultiSelect > div[data-baseweb] > div {{
            background-color: var(--input-bg) !important;
            color: var(--input-text) !important;
            border: 1px solid var(--border-color) !important;
            border-radius: var(--radius-sm) !important;
        }}
        div[data-baseweb="popover"] ul,
        div[data-baseweb="popover"] > div {{
            background-color: var(--bg-surface) !important;
            border: 1px solid var(--border-color) !important;
            border-radius: var(--radius-md) !important;
            box-shadow: var(--shadow-lg) !important;
        }}
        div[data-baseweb="popover"] li {{
            color: var(--text-primary) !important;
        }}
        div[data-baseweb="popover"] li:hover {{
            background-color: var(--bg-elevated) !important;
        }}

        /* ── Button Hierarchy ─────────────────────────────────────── */
        .stButton > button,
        .stDownloadButton > button,
        [data-testid="stFormSubmitButton"] > button {{
            border-radius: var(--radius-md) !important;
            font-weight: 600 !important;
            font-size: var(--text-sm) !important;
            padding: 0.5rem 1rem !important;
            border: 1px solid var(--border-color) !important;
            background-color: var(--btn-secondary-bg) !important;
            color: var(--text-primary) !important;
            transition: transform var(--transition-fast), box-shadow var(--transition-fast), background-color var(--transition-fast), border-color var(--transition-fast) !important;
        }}
        .stButton > button:hover,
        .stDownloadButton > button:hover,
        [data-testid="stFormSubmitButton"] > button:hover {{
            background-color: var(--btn-secondary-hover) !important;
            border-color: var(--border-strong) !important;
            transform: translateY(-1px);
            box-shadow: var(--shadow-sm);
        }}
        .stButton > button[kind="primary"],
        [data-testid="stFormSubmitButton"] > button[kind="primary"] {{
            background: linear-gradient(135deg, var(--primary), var(--accent)) !important;
            color: #FFFFFF !important;
            border: 1px solid transparent !important;
            box-shadow: 0 2px 10px var(--accent-glow) !important;
        }}
        .stButton > button[kind="primary"]:hover,
        [data-testid="stFormSubmitButton"] > button[kind="primary"]:hover {{
            box-shadow: 0 6px 18px var(--accent-glow) !important;
            filter: brightness(1.06);
        }}

        /* ── Tabs ─────────────────────────────────────────────────── */
        .stTabs [data-baseweb="tab-list"] {{
            background-color: var(--bg-elevated) !important;
            border: 1px solid var(--border-color) !important;
            border-radius: var(--radius-md) !important;
            padding: 0.25rem !important;
            gap: 0.25rem !important;
        }}
        .stTabs [data-baseweb="tab"] {{
            color: var(--text-muted) !important;
            border-radius: var(--radius-sm) !important;
            font-weight: 500 !important;
            padding: 0.45rem 0.9rem !important;
        }}
        .stTabs [aria-selected="true"] {{
            color: var(--primary) !important;
            background-color: var(--bg-surface) !important;
            font-weight: 600 !important;
            box-shadow: var(--shadow-sm) !important;
        }}

        /* ── Expanders ────────────────────────────────────────────── */
        .stExpander {{
            background-color: var(--bg-surface) !important;
            border: 1px solid var(--border-color) !important;
            border-radius: var(--radius-md) !important;
            box-shadow: var(--shadow-sm) !important;
        }}
        .stExpander summary {{
            color: var(--text-primary) !important;
            font-weight: 600 !important;
        }}

        /* ── Metrics ──────────────────────────────────────────────── */
        [data-testid="stMetric"] {{
            background-color: var(--bg-surface) !important;
            border: 1px solid var(--border-color) !important;
            border-radius: var(--radius-md) !important;
            padding: 0.85rem 1.05rem !important;
            box-shadow: var(--shadow-sm) !important;
        }}
        [data-testid="stMetricLabel"] > div {{
            color: var(--text-muted) !important;
            font-size: var(--text-xs) !important;
            text-transform: uppercase;
            letter-spacing: 0.04em;
        }}
        [data-testid="stMetricValue"] > div {{
            color: var(--text-primary) !important;
            font-weight: 700 !important;
        }}

        /* ── Progress Bar ─────────────────────────────────────────── */
        .stProgress > div > div > div > div {{
            background: linear-gradient(90deg, var(--primary), var(--accent)) !important;
            border-radius: var(--radius-pill) !important;
        }}
        .stProgress > div > div > div {{
            background-color: var(--bg-elevated) !important;
            border-radius: var(--radius-pill) !important;
        }}

        /* ── Alerts, Tables & Forms ───────────────────────────────── */
        .stAlert {{
            border-radius: var(--radius-md) !important;
            border: 1px solid var(--border-color) !important;
            background-color: var(--bg-surface) !important;
        }}
        .stDataFrame, .stTable {{
            background-color: var(--bg-surface) !important;
            border-radius: var(--radius-md) !important;
            overflow-x: auto !important;
        }}
        .stDataFrame table th {{
            background-color: var(--bg-elevated) !important;
            color: var(--text-muted) !important;
        }}
        .stDataFrame table td {{
            color: var(--text-primary) !important;
            border-color: var(--border-color) !important;
        }}
        [data-testid="stForm"] {{
            background-color: var(--bg-surface) !important;
            border: 1px solid var(--border-color) !important;
            border-radius: var(--radius-lg) !important;
            padding: 1.35rem 1.5rem !important;
            box-shadow: var(--shadow-sm) !important;
        }}
        .stCheckbox label, .stRadio label, .stToggle label {{
            color: var(--text-primary) !important;
        }}
        [data-testid="stFileUploader"] {{
            background-color: var(--bg-elevated) !important;
            border: 1px dashed var(--border-strong) !important;
            border-radius: var(--radius-md) !important;
            padding: 0.75rem !important;
        }}

        /* ── TalentIQ Reusable Component Classes ──────────────────── */
        .tiq-brand-lockup {{
            display: flex;
            align-items: center;
            gap: 0.65rem;
            padding: 0.25rem 0 0.35rem 0;
        }}
        .tiq-brand-mark {{
            width: 34px;
            height: 34px;
            border-radius: 10px;
            background: linear-gradient(135deg, var(--primary), var(--accent));
            color: #FFFFFF;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: 800;
            font-size: 0.95rem;
            box-shadow: 0 4px 12px var(--accent-glow);
            flex-shrink: 0;
        }}
        .tiq-brand-name {{
            font-size: 1.15rem;
            font-weight: 800;
            color: var(--text-primary);
            letter-spacing: -0.02em;
            line-height: 1.1;
        }}
        .tiq-brand-tagline {{
            font-size: 0.72rem;
            color: var(--text-muted);
            line-height: 1.3;
        }}

        .tiq-page-header {{
            background: var(--bg-surface);
            border: 1px solid var(--border-color);
            border-radius: var(--radius-lg);
            padding: 1.15rem 1.4rem;
            margin-bottom: 1.25rem;
            box-shadow: var(--shadow-sm);
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 1rem;
            flex-wrap: wrap;
        }}
        .tiq-page-title {{
            font-size: 1.45rem;
            font-weight: 700;
            color: var(--text-primary);
            margin: 0;
            letter-spacing: -0.02em;
        }}
        .tiq-page-sub {{
            font-size: var(--text-sm);
            color: var(--text-muted);
            margin: 0.25rem 0 0 0;
        }}

        .saas-card, .tiq-card {{
            background: var(--bg-surface);
            border: 1px solid var(--border-color);
            border-radius: var(--radius-lg);
            padding: 1.25rem 1.4rem;
            margin-bottom: 1rem;
            box-shadow: var(--shadow-sm);
            transition: border-color var(--transition-fast), box-shadow var(--transition-fast);
        }}
        .saas-card:hover, .tiq-card:hover {{
            border-color: var(--primary);
            box-shadow: var(--shadow-md);
        }}

        .kpi-card {{
            background: var(--bg-surface);
            border: 1px solid var(--border-color);
            border-top: 3px solid var(--primary);
            border-radius: var(--radius-lg);
            padding: 1.1rem 1.25rem;
            box-shadow: var(--shadow-sm);
            transition: transform var(--transition-fast), border-color var(--transition-fast), box-shadow var(--transition-fast);
            height: 100%;
        }}
        .kpi-card:hover {{
            transform: translateY(-2px);
            box-shadow: var(--shadow-md);
        }}
        .kpi-label {{
            font-size: var(--text-xs);
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: var(--text-muted);
            margin-bottom: 0.4rem;
        }}
        .kpi-value {{
            font-size: 1.85rem;
            font-weight: 700;
            color: var(--text-primary);
            line-height: 1.15;
            font-variant-numeric: tabular-nums;
        }}
        .kpi-sub {{
            font-size: 0.8rem;
            color: var(--secondary);
            margin-top: 0.3rem;
            font-weight: 500;
        }}

        .pill-badge, .tiq-badge {{
            display: inline-flex;
            align-items: center;
            gap: 0.3rem;
            padding: 0.24rem 0.7rem;
            border-radius: var(--radius-pill);
            font-size: var(--text-xs);
            font-weight: 600;
            background: var(--primary-soft);
            color: var(--secondary);
            border: 1px solid var(--accent-glow);
            margin-right: 0.35rem;
            margin-bottom: 0.35rem;
        }}
        .tiq-badge-success {{
            background: var(--success-soft);
            color: var(--success);
            border-color: var(--success-soft);
        }}
        .tiq-badge-warning {{
            background: var(--warning-soft);
            color: var(--warning);
            border-color: var(--warning-soft);
        }}
        .tiq-badge-error {{
            background: var(--error-soft);
            color: var(--error);
            border-color: var(--error-soft);
        }}
        .tiq-badge-neutral {{
            background: var(--bg-elevated);
            color: var(--text-muted);
            border-color: var(--border-color);
        }}

        .tiq-error-banner {{
            background: var(--error-soft);
            border: 1px solid var(--error);
            border-radius: var(--radius-md);
            padding: 0.9rem 1.15rem;
            color: var(--text-primary);
            margin: 0.5rem 0 1rem 0;
        }}
        .tiq-error-banner strong {{
            color: var(--error);
        }}

        .question-box {{
            background: var(--bg-elevated);
            border-left: 4px solid var(--primary);
            border-radius: var(--radius-md);
            padding: 1.2rem 1.4rem;
            margin: 0.75rem 0 1rem 0;
            font-size: 1.06rem;
            line-height: 1.6;
            color: var(--text-primary);
        }}

        .avatar-container {{
            display: flex;
            align-items: center;
            gap: 1rem;
            background: var(--bg-surface);
            border: 1px solid var(--border-color);
            border-radius: var(--radius-lg);
            padding: 1rem 1.25rem;
            margin-bottom: 1rem;
        }}
        .avatar-circle {{
            width: 56px;
            height: 56px;
            border-radius: 50%;
            background: linear-gradient(135deg, var(--primary), var(--accent));
            display: flex;
            align-items: center;
            justify-content: center;
            color: #FFFFFF;
            font-weight: 700;
            font-size: 1.35rem;
            flex-shrink: 0;
            box-shadow: 0 0 0 4px var(--accent-glow);
        }}

        /* ── Responsive Layout: Tablet & Laptop (<= {bp_tablet}) ──── */
        @media (max-width: {bp_tablet}) {{
            .main .block-container {{
                padding-left: 1.15rem !important;
                padding-right: 1.15rem !important;
            }}
            [data-testid="stHorizontalBlock"] {{
                flex-wrap: wrap !important;
                gap: 0.75rem !important;
            }}
            [data-testid="stHorizontalBlock"] > [data-testid="column"] {{
                min-width: calc(50% - 0.5rem) !important;
                flex: 1 1 calc(50% - 0.5rem) !important;
            }}
        }}

        /* ── Responsive Layout: Mobile (<= {bp_mobile}) ───────────── */
        @media (max-width: {bp_mobile}) {{
            .main .block-container {{
                padding-top: 4.25rem !important;
                padding-left: 0.85rem !important;
                padding-right: 0.85rem !important;
            }}
            [data-testid="stHorizontalBlock"] > [data-testid="column"] {{
                min-width: 100% !important;
                flex: 1 1 100% !important;
            }}
            .stButton > button,
            .stDownloadButton > button,
            [data-testid="stFormSubmitButton"] > button,
            .stTextInput > div > div > input {{
                min-height: 44px !important;
            }}
            .tiq-page-title {{
                font-size: 1.25rem !important;
            }}
            .kpi-value {{
                font-size: 1.5rem !important;
            }}
            [data-baseweb="tab-list"] {{
                overflow-x: auto !important;
                flex-wrap: nowrap !important;
                scrollbar-width: thin;
            }}
            header[data-testid="stHeader"]::before {{
                left: 3.4rem;
                font-size: 0.96rem;
            }}
            header[data-testid="stHeader"]::after {{
                left: 3.4rem;
                font-size: 0.66rem;
                max-width: calc(100vw - 8rem);
            }}
        }}

        /* ── Hide Streamlit Chrome ────────────────────────────────── */
        #MainMenu {{ visibility: hidden; }}
        footer {{ visibility: hidden; }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def plotly_template(theme: str = "dark") -> str:
    """Return the Plotly template name matching the current theme."""
    return "plotly_dark" if theme == "dark" else "plotly_white"
