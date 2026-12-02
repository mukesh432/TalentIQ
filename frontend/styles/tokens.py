"""
Centralized TalentIQ Design Token System.

Inspired by Linear, Stripe, Vercel, and Notion.
All colors, typography, spacing, radii, shadows, and breakpoints are defined here
and consumed by `frontend/styles/theme.py`, components, and charts.
"""

from typing import Any, Dict

BRAND_NAME = "TalentIQ"
BRAND_TAGLINE = "Practice Smarter. Interview Better. Get Hired."

# ── Color Palettes ────────────────────────────────────────────────────────────
COLOR_TOKENS: Dict[str, Dict[str, str]] = {
    "dark": {
        "--bg-primary": "#09090F",
        "--bg-surface": "#11111B",
        "--bg-card": "#11111B",
        "--bg-elevated": "#171725",
        "--primary": "#8B5CF6",
        "--secondary": "#A78BFA",
        "--accent": "#6366F1",
        "--accent-glow": "rgba(139, 92, 246, 0.20)",
        "--primary-soft": "rgba(139, 92, 246, 0.14)",
        "--text-primary": "#F8FAFC",
        "--text-secondary": "#A1A1AA",
        "--text-muted": "#A1A1AA",
        "--border-color": "#272738",
        "--border-strong": "#36364F",
        "--input-bg": "#171725",
        "--input-text": "#F8FAFC",
        "--btn-secondary-bg": "#171725",
        "--btn-secondary-hover": "#1F1F32",
        "--sidebar-bg": "#0D0D16",
        "--nav-active-bg": "rgba(139, 92, 246, 0.16)",
        "--nav-hover-bg": "rgba(139, 92, 246, 0.08)",
        "--success": "#10B981",
        "--success-soft": "rgba(16, 185, 129, 0.15)",
        "--warning": "#F59E0B",
        "--warning-soft": "rgba(245, 158, 11, 0.15)",
        "--error": "#EF4444",
        "--error-soft": "rgba(239, 68, 68, 0.15)",
        "--shadow-sm": "0 1px 3px rgba(0, 0, 0, 0.35)",
        "--shadow-md": "0 6px 20px rgba(0, 0, 0, 0.40)",
        "--shadow-lg": "0 12px 32px rgba(0, 0, 0, 0.50)",
        "--focus-ring": "0 0 0 3px rgba(139, 92, 246, 0.35)",
    },
    "light": {
        "--bg-primary": "#F8FAFC",
        "--bg-surface": "#FFFFFF",
        "--bg-card": "#FFFFFF",
        "--bg-elevated": "#F1F1F8",
        "--primary": "#7C3AED",
        "--secondary": "#8B5CF6",
        "--accent": "#4F46E5",
        "--accent-glow": "rgba(124, 58, 237, 0.14)",
        "--primary-soft": "rgba(124, 58, 237, 0.10)",
        "--text-primary": "#18181B",
        "--text-secondary": "#71717A",
        "--text-muted": "#71717A",
        "--border-color": "#E4E4E7",
        "--border-strong": "#D4D4D8",
        "--input-bg": "#FFFFFF",
        "--input-text": "#18181B",
        "--btn-secondary-bg": "#F1F1F8",
        "--btn-secondary-hover": "#E6E6F2",
        "--sidebar-bg": "#FFFFFF",
        "--nav-active-bg": "rgba(124, 58, 237, 0.11)",
        "--nav-hover-bg": "rgba(124, 58, 237, 0.06)",
        "--success": "#059669",
        "--success-soft": "rgba(5, 150, 105, 0.12)",
        "--warning": "#D97706",
        "--warning-soft": "rgba(217, 119, 6, 0.12)",
        "--error": "#DC2626",
        "--error-soft": "rgba(220, 38, 38, 0.12)",
        "--shadow-sm": "0 1px 3px rgba(24, 24, 27, 0.06)",
        "--shadow-md": "0 4px 16px rgba(24, 24, 27, 0.07)",
        "--shadow-lg": "0 10px 28px rgba(24, 24, 27, 0.10)",
        "--focus-ring": "0 0 0 3px rgba(124, 58, 237, 0.25)",
    },
}

# ── Typography, Spacing & Radius Tokens ───────────────────────────────────────
FOUNDATION_TOKENS: Dict[str, str] = {
    "--font-sans": "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
    "--font-mono": "'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace",
    "--text-xs": "0.75rem",
    "--text-sm": "0.875rem",
    "--text-base": "0.95rem",
    "--text-lg": "1.125rem",
    "--text-xl": "1.35rem",
    "--text-2xl": "1.75rem",
    "--space-1": "0.25rem",
    "--space-2": "0.5rem",
    "--space-3": "0.75rem",
    "--space-4": "1rem",
    "--space-5": "1.25rem",
    "--space-6": "1.5rem",
    "--space-8": "2rem",
    "--radius-sm": "8px",
    "--radius-md": "12px",
    "--radius-lg": "16px",
    "--radius-xl": "20px",
    "--radius-pill": "9999px",
    "--transition-fast": "150ms cubic-bezier(0.4, 0, 0.2, 1)",
    "--transition-base": "220ms cubic-bezier(0.4, 0, 0.2, 1)",
}

# ── Responsive Breakpoints ────────────────────────────────────────────────────
BREAKPOINTS: Dict[str, str] = {
    "desktop": "1200px",
    "laptop": "1024px",
    "tablet": "768px",
    "mobile": "480px",
}

# ── Chart Color Palette ───────────────────────────────────────────────────────
CHART_PALETTE: Dict[str, Any] = {
    "dark": {
        "primary": "#8B5CF6",
        "primary_fill": "rgba(139, 92, 246, 0.18)",
        "secondary": "#A78BFA",
        "accent": "#6366F1",
        "success": "#10B981",
        "warning": "#F59E0B",
        "text": "#F8FAFC",
        "muted": "#A1A1AA",
        "grid": "rgba(161, 161, 170, 0.14)",
    },
    "light": {
        "primary": "#7C3AED",
        "primary_fill": "rgba(124, 58, 237, 0.14)",
        "secondary": "#8B5CF6",
        "accent": "#4F46E5",
        "success": "#059669",
        "warning": "#D97706",
        "text": "#18181B",
        "muted": "#71717A",
        "grid": "rgba(113, 113, 122, 0.14)",
    },
}


def get_theme_tokens(theme: str = "dark") -> Dict[str, str]:
    """Return merged color + foundation CSS custom properties for the given theme."""
    mode = "light" if theme == "light" else "dark"
    return {**FOUNDATION_TOKENS, **COLOR_TOKENS[mode]}


def get_chart_palette(theme: str = "dark") -> Dict[str, str]:
    """Return Plotly chart colors for the active theme."""
    mode = "light" if theme == "light" else "dark"
    return CHART_PALETTE[mode]
