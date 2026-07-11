"""
Build an updated PDF resume for Zark Abid.

Adds Python/Django experience (MosAIQ LQA project) and broadens skills
beyond PHP/Laravel-only. Preserves the original structure and tone.
"""

from pathlib import Path

from reportlab.lib.enums import TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    ListFlowable,
    ListItem,
    HRFlowable,
    KeepTogether,
)


OUTPUT = Path(__file__).resolve().parent.parent / "zark-abid-backend-resume.pdf"


# ---------------------------------------------------------------------------
# Styles
# ---------------------------------------------------------------------------

styles = getSampleStyleSheet()

NAME = ParagraphStyle(
    "Name",
    parent=styles["Title"],
    fontName="Helvetica-Bold",
    fontSize=20,
    leading=24,
    alignment=TA_LEFT,
    textColor=colors.HexColor("#0F172A"),
    spaceAfter=2,
)

HEADLINE = ParagraphStyle(
    "Headline",
    parent=styles["Normal"],
    fontName="Helvetica",
    fontSize=11.5,
    leading=14,
    textColor=colors.HexColor("#334155"),
    spaceAfter=2,
)

CONTACT = ParagraphStyle(
    "Contact",
    parent=styles["Normal"],
    fontName="Helvetica",
    fontSize=9.5,
    leading=12,
    textColor=colors.HexColor("#475569"),
    spaceAfter=6,
)

SECTION = ParagraphStyle(
    "Section",
    parent=styles["Heading2"],
    fontName="Helvetica-Bold",
    fontSize=10,
    leading=12,
    textColor=colors.HexColor("#0F172A"),
    spaceBefore=5,
    spaceAfter=1,
)

ROLE = ParagraphStyle(
    "Role",
    parent=styles["Normal"],
    fontName="Helvetica-Bold",
    fontSize=9.5,
    leading=11.5,
    textColor=colors.HexColor("#0F172A"),
    spaceBefore=3,
    spaceAfter=0,
)

COMPANY = ParagraphStyle(
    "Company",
    parent=styles["Normal"],
    fontName="Helvetica-Oblique",
    fontSize=8.5,
    leading=10.5,
    textColor=colors.HexColor("#475569"),
    spaceAfter=1,
)

BODY = ParagraphStyle(
    "Body",
    parent=styles["Normal"],
    fontName="Helvetica",
    fontSize=8.75,
    leading=11,
    textColor=colors.HexColor("#111827"),
    alignment=TA_JUSTIFY,
    spaceAfter=1,
)

BULLET = ParagraphStyle(
    "Bullet",
    parent=BODY,
    fontSize=8.75,
    leading=11,
    leftIndent=10,
    bulletIndent=0,
    alignment=TA_LEFT,
    spaceAfter=0,
)


def hr():
    return HRFlowable(
        width="100%",
        thickness=0.6,
        color=colors.HexColor("#CBD5E1"),
        spaceBefore=2,
        spaceAfter=4,
    )


def bullets(items):
    return ListFlowable(
        [ListItem(Paragraph(t, BULLET), leftIndent=10, spaceBefore=0)
         for t in items],
        bulletType="bullet",
        start="•",
        bulletFontName="Helvetica",
        bulletFontSize=8,
        leftIndent=12,
        spaceBefore=0,
        spaceAfter=1,
    )


# ---------------------------------------------------------------------------
# Content
# ---------------------------------------------------------------------------

def build_story():
    story = []

    # Header
    story.append(Paragraph("ZARK ABID", NAME))
    story.append(Paragraph(
        "Senior Backend Developer — Python / Django &amp; PHP / Laravel",
        HEADLINE,
    ))
    story.append(Paragraph(
        "Lahore, Pakistan  |  +92 316 4361158  |  "
        '<link href="mailto:zarkabid2511@gmail.com" color="#1D4ED8">'
        "zarkabid2511@gmail.com</link>  |  "
        '<link href="https://linkedin.com/in/zark-abid" color="#1D4ED8">'
        "linkedin.com/in/zark-abid</link>  |  "
        '<link href="https://github.com/zarkabid25" color="#1D4ED8">'
        "github.com/zarkabid25</link>",
        CONTACT,
    ))
    story.append(hr())

    # Summary
    story.append(Paragraph("PROFESSIONAL SUMMARY", SECTION))
    story.append(Paragraph(
        "Senior Backend Developer with 5+ years of experience designing and building "
        "scalable, high-performance web applications and REST APIs. Comfortable across "
        "<b>Python (Django, Django REST Framework, Celery)</b> and "
        "<b>PHP (Laravel, CodeIgniter)</b> stacks, with hands-on experience integrating "
        "LLM providers (OpenAI, Anthropic, Google Gemini), designing async task pipelines, "
        "and shipping production systems for logistics, insurance-tech, e-commerce, and "
        "AI / language-quality platforms. Proven ability to optimize performance, handle "
        "high-traffic systems, and collaborate with international remote teams across "
        "Denmark and Italy.",
        BODY,
    ))

    # Skills
    story.append(Paragraph("TECHNICAL SKILLS", SECTION))
    skills = [
        ("Languages", "Python, PHP, JavaScript / TypeScript, SQL, HTML5, CSS3."),
        ("Python / Backend",
         "Django 4/5, Django REST Framework, FastAPI, Flask, "
         "Celery (threads &amp; prefork pools), django-celery-beat, Redis, "
         "drf-yasg (Swagger / OpenAPI), Pydantic, SimpleJWT, Fernet encryption, "
         "pandas, openpyxl, lxml, RapidFuzz / Levenshtein."),
        ("PHP / Backend",
         "Laravel 8–12, CodeIgniter, PHPUnit, Composer, queue workers, scheduled jobs, "
         "Laravel Mix / Webpack."),
        ("AI &amp; LLM Integrations",
         "OpenAI SDK, Anthropic SDK, Google Generative AI / Gemini SDK, provider "
         "abstraction &amp; failover, prompt versioning, token cost estimation, "
         "translation-memory-based prompt injection and post-processing."),
        ("APIs &amp; Integrations",
         "RESTful API design, Stripe, PayPal, Altapay, Twilio, Brevo (Sendinblue), "
         "Google Maps API, Apple Sign In, Google OAuth, Facebook OAuth, Microsoft OAuth."),
        ("Databases",
         "PostgreSQL, MySQL, Redis; indexing, normalization, query tuning, "
         "soft-delete patterns, migrations at scale."),
        ("Frontend (working knowledge)",
         "AngularJS, Vue.js, Next.js / React integration points, jQuery, Bootstrap, "
         "Tailwind."),
        ("Architecture",
         "MVC, SOLID, service / repository layering, scalable system design, "
         "authentication &amp; authorization (JWT, dual-user auth), microservice "
         "patterns, queue-based background jobs, scheduled cron tasks."),
        ("DevOps &amp; Tooling",
         "Docker &amp; Docker Compose, Docker Swarm, Nginx, Gunicorn, Git / GitHub / "
         "GitLab / Bitbucket, CI/CD, Postman, Agile / Scrum."),
    ]
    for label, body in skills:
        story.append(Paragraph(f"<b>{label}:</b> {body}", BODY))

    # Experience
    story.append(Paragraph("PROFESSIONAL EXPERIENCE", SECTION))

    # --- Luxsit ---
    story.append(Paragraph(
        "Senior Backend Developer (Python / Django &amp; Laravel / PHP)", ROLE))
    story.append(Paragraph(
        "Luxsit Technologies (Pvt.) Ltd., Lahore, Pakistan  |  Sep 2024 – Present",
        COMPANY,
    ))
    story.append(bullets([
        "Contributing to <b>MosAIQ LQA</b>, a Django 5 + DRF + Celery Language "
        "Quality Assurance platform that runs translation files through dual AI "
        "agents (OpenAI / Anthropic / Gemini) and a multi-stage human review workflow.",
        "Designed and developed scalable REST APIs powering real-time applications "
        "used by international clients.",
        "Reduced average API response time by ~40% by optimizing database queries, "
        "adding indexes, and refactoring backend logic.",
        "Built and maintained backend systems for products including Zavsync, Zavco, "
        "and NXL.",
        "Collaborated with clients in Denmark to deliver production-ready solutions "
        "on tight release cycles.",
        "Improved system reliability and scalability for high-traffic applications "
        "through queue offloading and caching.",
    ]))

    # --- JetClean ---
    story.append(Paragraph(
        "Senior Backend Developer, Contract (Laravel / PHP)", ROLE))
    story.append(Paragraph(
        "JetClean, Denmark  |  Remote Contract  |  Jul 2025 – Present", COMPANY))
    story.append(bullets([
        "Contract backend engineer on JetClean, a Laravel 12 multi-dashboard "
        "clothes-cleaning service platform serving four user roles: Admin, "
        "Supplier, Driver, and User.",
        "Design and maintain RESTful APIs consumed by the AngularJS user SPA and "
        "native mobile clients.",
        "Integrated Altapay payment processing, Twilio SMS, and Brevo email, plus "
        "social authentication with Apple, Google, and Facebook.",
        "Implemented recurring bookings, route optimization, invoice generation, "
        "and comprehensive activity logging.",
        "Delivered multi-language support (Danish / English), queue-based "
        "background jobs, and scheduled cron tasks in production.",
        "Stack: PHP 8.2+, Laravel 12.x, MySQL, AngularJS, Bootstrap 5, "
        "Laravel Mix / Webpack, Redis.",
    ]))

    # --- TechVerdi ---
    story.append(Paragraph("Senior Software Engineer (Laravel / PHP)", ROLE))
    story.append(Paragraph(
        "TechVerdi, Italy  |  Remote, Part-time  |  Aug 2025 – June 2026", COMPANY))
    story.append(bullets([
        "Developed backend systems for SaaS platforms including Teamiy "
        "(AI-powered HRM) and Flecso.",
        "Built secure and scalable APIs supporting real-time features and "
        "third-party integrations.",
        "Improved system efficiency through query optimization and structured, "
        "modular architecture.",
        "Worked with a distributed international team in a remote agile environment.",
    ]))

    # --- Ozoned ---
    story.append(Paragraph("Senior Software Engineer (Laravel / PHP)", ROLE))
    story.append(Paragraph("Ozoned Digital  |  Jul 2023 – Jul 2025", COMPANY))
    story.append(bullets([
        "Built and maintained insurance-tech platforms used across multiple countries.",
        "Developed secure APIs and backend modules using Laravel, following SOLID "
        "principles.",
        "Improved database performance through indexing and query optimization on "
        "large datasets.",
        "Integrated third-party services (payments, notifications, analytics) to "
        "extend product functionality.",
    ]))

    # --- LeadConcept ---
    story.append(Paragraph("PHP / Laravel Developer", ROLE))
    story.append(Paragraph("LeadConcept Software House  |  Feb 2022 – Jun 2023", COMPANY))
    story.append(bullets([
        "Developed e-commerce and gaming platforms with scalable backend architecture.",
        "Integrated payment gateways (Stripe, PayPal) for secure transactions.",
        "Built reusable modules and shared libraries to improve development "
        "efficiency across teams.",
        "Optimized application performance and reduced page load times.",
    ]))

    # --- Raheem Tech ---
    story.append(Paragraph("Web Developer (Laravel / PHP)", ROLE))
    story.append(Paragraph("Raheem Tech Software House  |  Feb 2020 – Jan 2022", COMPANY))
    story.append(bullets([
        "Developed logistics and service-based applications with Laravel and MySQL.",
        "Implemented real-time tracking systems using Google Maps APIs.",
        "Built order management systems and admin dashboards.",
        "Designed backend workflows for scalable, high-volume operations.",
    ]))

    # Projects
    story.append(Paragraph("SELECTED PROJECTS", SECTION))

    # MosAIQ (new — Python)
    story.append(Paragraph(
        "MosAIQ LQA — AI-Powered Language Quality Assurance Platform", ROLE))
    story.append(Paragraph(
        "Tech: Python, Django 5, Django REST Framework, Celery, PostgreSQL, "
        "Redis, OpenAI / Anthropic / Gemini, Docker, Nginx, Next.js frontend",
        COMPANY,
    ))
    story.append(bullets([
            "Contributed to a multi-tenant SaaS backend that processes translation "
            "files (XLSX, CSV, XLIFF, MQXLIFF, SDLXLIFF, XTM-XLIFF) through dual AI "
            "agents to detect MQM (Multidimensional Quality Metrics) errors and "
            "score translation quality.",
            "Worked across 20+ Django apps including <b>jobs</b>, <b>lqa</b>, "
            "<b>translation_memory</b>, <b>term_base</b>, <b>style_guide</b>, "
            "<b>quality</b>, <b>ai_providers</b>, <b>clients</b>, and <b>vendors</b>.",
            "Built and extended <b>Celery pipelines</b> (threads pool for async LLM "
            "calls) covering AI processing, bulk file upload, file merging, and "
            "translation-memory suppression with per-job audit logs.",
            "Implemented a <b>provider-agnostic LLM layer</b> (OpenAI, Anthropic, "
            "Google Gemini) with Fernet-encrypted API keys, prompt versioning, "
            "token-cost estimation, and daily model-pricing sync via Celery Beat.",
            "Designed a <b>multi-stage vendor review workflow</b> (First Review &gt; "
            "Translator &gt; Reviewer 2 &gt; Arbitrator) with locked-segment filters, "
            "per-error visibility cascade, and stage-completion services.",
            "Delivered a <b>Translation Memory (References)</b> feature with two-layer "
            "AI integration: pre-AI prompt injection of matching TM rows and post-AI "
            "error suppression with a full audit trail on <i>AIProcessingResult</i>.",
            "Added <b>public identifiers</b> (base62 nanoid <i>uuid</i> + human-readable "
            "<i>slug</i>) across 10 core models, backfilled via a management command "
            "with <i>bulk_update</i> to keep the frontend contract unchanged.",
            "Built the <b>analytics dashboard API</b> (summary, error-breakdown, "
            "quality-trend, risk-matrix, insights, jobs-efficiency) with server-side "
            "filtering and role-based access.",
            "Hardened auth with a <b>dual-user JWT authenticator</b> (internal staff "
            "vs. client-portal users) plus Microsoft OAuth, refresh-token blacklist, "
            "and password reset flows.",
        ]))

    story.append(Paragraph("JetClean — Clothes Cleaning Service Platform", ROLE))
    story.append(Paragraph(
        "Tech: Laravel 12, AngularJS, MySQL, Altapay, Twilio, Brevo  |  "
        '<link href="https://app.jetclean.dk/" color="#1D4ED8">'
        "https://app.jetclean.dk/</link>",
        COMPANY,
    ))
    story.append(Paragraph(
        "Multi-dashboard SaaS (Admin, Supplier, Driver, User) with recurring "
        "bookings, route optimization, multi-language (DA / EN), invoice generation, "
        "and full activity logging.",
        BODY,
    ))

    story.append(Paragraph("Nordic Xpress Limousine (NXL)", ROLE))
    story.append(Paragraph(
        "Tech: Laravel, REST APIs, MySQL  |  "
        '<link href="https://www.nordicxpresslimousine.dk/" color="#1D4ED8">'
        "https://www.nordicxpresslimousine.dk/</link>",
        COMPANY,
    ))
    story.append(Paragraph(
        "Backend for a taxi and airport-pickup booking platform with scalable APIs "
        "and third-party integrations for international bookings.",
        BODY,
    ))

    story.append(Paragraph("Dabos — Shipment Tracking System", ROLE))
    story.append(Paragraph(
        "Tech: Laravel, Google Maps API, Stripe, PayPal  |  "
        '<link href="https://dabos.com/" color="#1D4ED8">https://dabos.com/</link>',
        COMPANY,
    ))
    story.append(Paragraph(
        "Real-time shipment tracking with live location updates, logistics "
        "management, and integrated payment processing.",
        BODY,
    ))

    story.append(Paragraph("Otozai — Car Auction Platform", ROLE))
    story.append(Paragraph(
        "Tech: Laravel, MySQL  |  "
        '<link href="https://otoz.ai/" color="#1D4ED8">https://otoz.ai/</link>',
        COMPANY,
    ))
    story.append(Paragraph(
        "Multi-role platform (Admin, Dealer, Customer) covering the full auction "
        "lifecycle: bidding, orders, and quotations.",
        BODY,
    ))

    story.append(Paragraph("Teamiy — AI-Powered HRM System", ROLE))
    story.append(Paragraph(
        "Tech: Laravel, MySQL, REST APIs  |  "
        '<link href="https://teamiy.io/" color="#1D4ED8">https://teamiy.io/</link>',
        COMPANY,
    ))
    story.append(Paragraph(
        "HRM with employee management, payroll, leave tracking, subscription "
        "billing, and an AI assistant for real-time user queries.",
        BODY,
    ))

    # Education
    story.append(Paragraph("EDUCATION", SECTION))
    story.append(Paragraph("Bachelor of Science in Computer Science", ROLE))
    story.append(Paragraph("Virtual University of Pakistan", COMPANY))

    # Certifications
    story.append(Paragraph("CERTIFICATIONS", SECTION))
    story.append(Paragraph(
        "Self-directed continuous learning in Python / Django, Celery &amp; async "
        "task pipelines, LLM integration (OpenAI / Anthropic / Gemini), Laravel, "
        "REST API design, database optimization, and system architecture. "
        "Certifications available on request.",
        BODY,
    ))

    # Languages
    story.append(Paragraph("LANGUAGES", SECTION))
    story.append(Paragraph("English (Professional), Urdu (Native)", BODY))

    return story


def main():
    doc = SimpleDocTemplate(
        str(OUTPUT),
        pagesize=LETTER,
        leftMargin=0.5 * inch,
        rightMargin=0.5 * inch,
        topMargin=0.4 * inch,
        bottomMargin=0.4 * inch,
        title="Zark Abid — Senior Backend Developer",
        author="Zark Abid",
    )
    doc.build(build_story())
    print(f"Wrote {OUTPUT}")


if __name__ == "__main__":
    main()
