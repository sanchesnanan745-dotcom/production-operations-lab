CUSTOM_CSS = """
<style>
    .block-container {
        padding-top: 2.25rem;
        padding-bottom: 2.5rem;
        max-width: 1280px;
    }

    .lab-brandbar {
        position: sticky;
        top: 0;
        z-index: 1000;
        display: grid;
        grid-template-columns: minmax(180px, 300px) minmax(0, 1fr) minmax(180px, 300px);
        align-items: center;
        min-height: 78px;
        margin: 0 0 0.75rem;
        padding: 0.4rem 0;
        background: #f8fafc;
        border-bottom: 1px solid #e5e7eb;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
    }

    .lab-brand-logo {
        display: flex;
        align-items: center;
        justify-content: flex-start;
        min-width: 0;
    }

    .lab-brand-logo img,
    .lab-brand-logo svg {
        display: block;
        width: min(285px, 100%);
        height: auto;
    }

    .lab-brand-title {
        color: #0f172a;
        text-align: center;
        font-size: 1.85rem;
        font-weight: 800;
        line-height: 1.25;
        letter-spacing: 0;
        white-space: nowrap;
    }

    [data-testid="stSidebar"] {
        background: #ffffff;
        border-right: 1px solid #e5e7eb;
    }

    .lab-topbar {
        display: grid;
        grid-template-columns: minmax(0, 1fr) auto;
        gap: 1rem;
        align-items: center;
        min-height: 72px;
        padding: 1rem 1.1rem;
        margin: 0.35rem 0 1.1rem;
        border: 1px solid #dbeafe;
        border-left: 4px solid #2563eb;
        border-radius: 8px;
        background: #ffffff;
        overflow: visible;
        box-sizing: border-box;
    }

    .lab-topbar-main {
        min-width: 0;
    }

    .lab-topbar-title {
        color: #0f172a;
        font-weight: 700;
        font-size: 1rem;
        line-height: 1.45;
        overflow-wrap: anywhere;
    }

    .lab-topbar-meta {
        color: #475569;
        font-size: 0.88rem;
        margin-top: 0.15rem;
        line-height: 1.45;
        overflow-wrap: anywhere;
    }

    .lab-save-status {
        color: #166534;
        background: #dcfce7;
        border: 1px solid #bbf7d0;
        border-radius: 999px;
        padding: 0.25rem 0.7rem;
        white-space: nowrap;
        font-size: 0.85rem;
        line-height: 1.35;
    }

    @media (max-width: 760px) {
        .block-container {
            padding-top: 2.75rem;
        }

        .lab-brandbar {
            grid-template-columns: 1fr;
            gap: 0.4rem;
            min-height: 0;
        }

        .lab-brand-logo {
            justify-content: center;
        }

        .lab-brand-logo img,
        .lab-brand-logo svg {
            width: min(250px, 92vw);
        }

        .lab-brand-title {
            font-size: 1.2rem;
            white-space: normal;
        }

        .lab-topbar {
            grid-template-columns: 1fr;
            gap: 0.65rem;
        }

        .lab-save-status {
            width: fit-content;
        }
    }

    .lab-card {
        padding: 1.1rem;
        border: 1px solid #e5e7eb;
        border-radius: 8px;
        background: #ffffff;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    }

    .lab-muted {
        color: #64748b;
        font-size: 0.86rem;
    }

    .lab-card-value {
        color: #0f172a;
        font-size: 1.1rem;
        line-height: 1.8;
    }

    .lab-action-row {
        display: flex;
        flex-wrap: wrap;
        gap: 0.5rem;
        align-items: center;
    }

    .lab-placeholder {
        padding: 1.25rem;
        border: 1px dashed #bfdbfe;
        border-radius: 8px;
        background: #f8fafc;
        color: #334155;
    }

    .lab-guide {
        margin: 0.8rem 0 1.15rem;
        padding: 1rem 1.15rem;
        border: 1px solid #bfdbfe;
        border-left: 4px solid #2563eb;
        border-radius: 8px;
        background: #f8fafc;
        color: #334155;
    }

    .lab-guide-title {
        color: #0f172a;
        font-weight: 800;
        margin-bottom: 0.45rem;
    }

    .lab-guide ul {
        margin: 0;
        padding-left: 1.25rem;
    }

    .lab-guide li {
        margin: 0.18rem 0;
        line-height: 1.65;
    }

    .lab-bom-level-1 {
        font-weight: 700;
        color: #1d4ed8;
    }

    .lab-bom-level-2 {
        margin-left: 1.5rem;
        color: #334155;
    }

    .home-hero {
        padding: 1.35rem 0 0.4rem;
    }

    .home-eyebrow {
        display: inline-flex;
        align-items: center;
        padding: 0.22rem 0.65rem;
        margin-bottom: 0.9rem;
        border: 1px solid #bfdbfe;
        border-radius: 999px;
        color: #1d4ed8;
        background: #eff6ff;
        font-size: 0.86rem;
        font-weight: 700;
    }

    .home-hero h2 {
        margin: 0 0 0.8rem;
        color: #0f172a;
        font-size: 2rem;
        line-height: 1.26;
        font-weight: 800;
        letter-spacing: 0;
    }

    .home-hero p {
        max-width: 680px;
        margin: 0;
        color: #475569;
        font-size: 1.02rem;
        line-height: 1.9;
    }

    .home-goal-card {
        min-height: 150px;
        padding: 1rem;
        border: 1px solid #e2e8f0;
        border-top: 4px solid #2563eb;
        border-radius: 8px;
        background: #ffffff;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    }

    .home-goal-title {
        color: #0f172a;
        font-weight: 800;
        font-size: 1rem;
        margin-bottom: 0.45rem;
    }

    .home-goal-body {
        color: #475569;
        font-size: 0.92rem;
        line-height: 1.7;
    }

    .home-flow {
        display: flex;
        flex-wrap: wrap;
        gap: 0.7rem;
        align-items: center;
        margin: 0.25rem 0 1.15rem;
    }

    .home-flow span {
        position: relative;
        display: inline-flex;
        align-items: center;
        min-height: 2.25rem;
        padding: 0.35rem 0.78rem;
        border: 1px solid #bfdbfe;
        border-radius: 8px;
        color: #1e3a8a;
        background: #eff6ff;
        font-weight: 700;
        font-size: 0.92rem;
    }

    .home-flow span:not(:last-child)::after {
        content: ">";
        color: #64748b;
        position: absolute;
        right: -0.58rem;
        font-weight: 700;
    }

    .home-section-card {
        min-height: 252px;
        padding: 1.15rem 1.2rem;
        border: 1px solid #e5e7eb;
        border-radius: 8px;
        background: #ffffff;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    }

    .home-section-card h3 {
        margin: 0 0 0.65rem;
        color: #0f172a;
        font-size: 1.18rem;
        font-weight: 800;
    }

    .home-section-card p,
    .home-section-card li {
        color: #475569;
        line-height: 1.8;
        font-size: 0.95rem;
    }

    .home-section-card ul {
        margin: 0.7rem 0 0;
        padding-left: 1.25rem;
    }

    .home-start-band {
        margin-top: 1.2rem;
        padding: 1rem 1.15rem;
        border: 1px solid #bbf7d0;
        border-left: 4px solid #22c55e;
        border-radius: 8px;
        background: #f0fdf4;
        color: #166534;
        line-height: 1.7;
    }

    .home-start-band strong {
        display: block;
        color: #14532d;
        font-size: 1rem;
    }

    .home-start-band span {
        color: #166534;
    }

    [data-testid="stPageLink"] a {
        min-height: 2.25rem;
        align-items: center;
    }
</style>
"""
