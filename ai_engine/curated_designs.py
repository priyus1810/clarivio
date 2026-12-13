"""Fast-first Design Intelligence, Diversity Engine, Smart Ranking, and Curated Website UI Mockups.

Provides immediate (<15ms) website design understanding, category detection across
10 industry domains, dynamic relevance ranking, strict 5+5 layout diversity, and
high-DPI multi-section SVG UI mockups tailored to client requirements.

All curated templates carry strict internal provenance (`image_source="curated_template"`,
`is_curated_template=True`) clearly separated from real AI-generated visuals.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import hashlib
import re
import textwrap
from typing import Any
from xml.sax.saxutils import escape

from ai_engine.schemas import (
    ColorPaletteRecommendation,
    DesignConcept,
    DesignConceptSpec,
    DesignRecommendations,
    DesignSuite,
    TypographyRecommendation,
    WebsiteDesignIntelligence,
)


@dataclass(frozen=True)
class CategoryMeta:
    key: str
    website_type: str
    primary_purpose: str
    target_audience: str
    key_actions: tuple[str, ...]
    domain_hint: str
    nav_links: tuple[str, ...]
    hero_headline: str
    hero_subcopy: str
    primary_cta: str
    secondary_cta: str
    cards: tuple[tuple[str, str, str], ...]
    preferred_presets: tuple[str, ...]


_CATEGORY_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\b(?:cafe|coffee|bakery|cake|pastry|restaurant|bistro|dining|menu|food|culinary)\b", "restaurant_cafe"),
    (r"\b(?:automobile|automotive|vehicle|car|auto|dealership|ev|showroom|test\s*drive|motors)\b", "automobile"),
    (r"\b(?:ecommerce|e-commerce|shop|store|clothing|boutique|checkout|cart|apparel|product\s+catalog|merch|fashion|skincare)\b", "ecommerce"),
    (r"\b(?:dental|dentist|clinic|medical|healthcare|hospital|doctor|patient|telehealth|pharmacy|therapy)\b", "healthcare"),
    (r"\b(?:student\s+portal|education|course|learning|lms|school|academy|bootcamp|tutor|training|university|campus|grades)\b", "educational"),
    (r"\b(?:real\s*estate|property|properties|listing|apartment|villa|realtor|brokerage|housing)\b", "real_estate"),
    (r"\b(?:mobile\s+app(?:lication)?|ios\s+app|android\s+app|react\s+native|flutter\s+app|smartphone\s+app)\b", "mobile_app"),
    (r"\b(?:saas|software|platform|b2b|crm|api|cloud|automation|workspace)\b", "saas"),
    (r"\b(?:dashboard|analytics|admin\s+panel|reporting\s+tool|metrics\s+portal|telemetry)\b", "dashboard"),
    (r"\b(?:portfolio|photography|photographer|architect|freelancer|artist|personal\s+site|showcase|designer)\b", "portfolio"),
    (r"\b(?:agency|creative\s+studio|branding|marketing\s+studio|design\s+studio)\b", "agency"),
    (r"\b(?:booking|appointment|reservation|salon|spa|fitness|gym)\b", "business"),
    (r"\b(?:business|company|corporate|consulting|firm|advisory|enterprise)\b", "business"),
)

_CATEGORIES: dict[str, CategoryMeta] = {
    "restaurant_cafe": CategoryMeta(
        key="restaurant_cafe",
        website_type="Cafe & Restaurant Website",
        primary_purpose="Showcase artisan menu items, gallery ambiance, and drive online table reservations.",
        target_audience="Local coffee enthusiasts, brunch diners, and regular patrons",
        key_actions=("Explore seasonal menu", "Reserve a table", "Browse food gallery", "Contact location"),
        domain_hint="atelier-roast.cafe",
        nav_links=("Menu", "Reservations", "Gallery", "Contact"),
        hero_headline="Small-batch espresso & artisan plates served warm.",
        hero_subcopy="Fresh pastries baked each morning — view our seasonal menu or book your table online.",
        primary_cta="Reserve a Table",
        secondary_cta="Explore Menu",
        cards=(
            ("Single-Origin Espresso", "Seasonal roast & pour-over bar", "$6.50"),
            ("Artisan Bakery Plates", "Brioche, sourdough & morning tarts", "$14.00"),
            ("Table Reservations", "Instant patio & indoor seating", "Book Online"),
        ),
        preferred_presets=("luxury-editorial", "organic-natural", "action-concierge", "panorama-showcase", "brand-direction-board"),
    ),
    "portfolio": CategoryMeta(
        key="portfolio",
        website_type="Personal Portfolio Website",
        primary_purpose="Present signature work, creative process, and convert visitors into inquiries.",
        target_audience="Hiring managers, founders, and prospective clients",
        key_actions=("Browse case studies", "Read background & skills", "Download CV", "Send inquiry"),
        domain_hint="studio-archive.design",
        nav_links=("Work", "Case Studies", "About", "Contact"),
        hero_headline="Selected digital work shaped with clarity & restraint.",
        hero_subcopy="Independent product designer crafting digital systems, brand identities, and responsive web experiences.",
        primary_cta="View Selected Work",
        secondary_cta="Contact Me",
        cards=(
            ("Case Study Showcase", "Project outcomes & visual hierarchy", "Featured"),
            ("Process & Capabilities", "Strategy, UI architecture & systems", "Approach"),
            ("Direct Inquiry Flow", "Availability & project brief intake", "Contact"),
        ),
        preferred_presets=("minimal-modern", "luxury-editorial", "magazine-masthead", "premium-dark", "brand-direction-board"),
    ),
    "ecommerce": CategoryMeta(
        key="ecommerce",
        website_type="E-Commerce Storefront",
        primary_purpose="Showcase collections, filter products smoothly, and convert shoppers through fast checkout.",
        target_audience="Online shoppers discovering curated collections",
        key_actions=("Browse catalog & filters", "Inspect product details", "Add to bag & checkout"),
        domain_hint="storefront.shop",
        nav_links=("Catalog", "Collections", "Reviews", "Cart"),
        hero_headline="Curated online storefront engineered for fast discovery.",
        hero_subcopy="Filter catalog items effortlessly, inspect detailed product specs, and complete express checkout.",
        primary_cta="Shop Collection",
        secondary_cta="Browse Catalog",
        cards=(
            ("Curated Storefront", "Hero spotlight & quick collection entry", "Homepage"),
            ("Filterable Product Grid", "Faceted search & live inventory sorting", "Catalog"),
            ("Express Checkout Flow", "Cart drawer, sizing & transparent delivery", "Checkout"),
        ),
        preferred_presets=("luxury-editorial", "catalog-filter-grid", "product-detail-showcase", "mobile-screens-trio", "brand-direction-board"),
    ),
    "automobile": CategoryMeta(
        key="automobile",
        website_type="Automobile Showcase Website",
        primary_purpose="Present vehicle models, performance specs, financing options, and book test drives.",
        target_audience="Car buyers, EV enthusiasts, and fleet customers",
        key_actions=("Compare vehicle models", "Inspect specs & gallery", "Schedule test drive", "Calculate financing"),
        domain_hint="apex-motors.auto",
        nav_links=("Models", "Inventory", "Test Drive", "Financing"),
        hero_headline="Precision engineering built for effortless electric range.",
        hero_subcopy="Explore curated inventory, compare trim specifications, and reserve a private test drive.",
        primary_cta="Book Test Drive",
        secondary_cta="Explore Inventory",
        cards=(
            ("Flagship Model Lineup", "Range telemetry & performance trims", "Featured"),
            ("Live Vehicle Inventory", "Filter body style, pricing & arrival", "In Stock"),
            ("Private Test Drive Booking", "Instant showroom slot & financing guide", "Book Online"),
        ),
        preferred_presets=("premium-dark", "contemporary-bold", "catalog-filter-grid", "action-concierge", "panorama-showcase"),
    ),
    "saas": CategoryMeta(
        key="saas",
        website_type="SaaS Product & Dashboard Platform",
        primary_purpose="Communicate product value quickly, demonstrate live UI workflows, and capture free trials.",
        target_audience="Product teams, engineering leads, and business founders",
        key_actions=("Start free trial", "Explore analytics dashboard", "Compare pricing tiers", "Book demo"),
        domain_hint="workflow-app.io",
        nav_links=("Product", "Analytics", "Pricing", "Docs"),
        hero_headline="Turn unstructured data into clear automated workflows.",
        hero_subcopy="Real-time analytics dashboards, team permissions, and automated API workflows in one workspace.",
        primary_cta="Start Free Trial",
        secondary_cta="Explore Dashboard",
        cards=(
            ("Live Telemetry Overview", "KPI tracking & operational reporting", "Dashboard"),
            ("Automated Sync Engine", "Webhooks, role access & API pipelines", "Workflows"),
            ("Transparent Plan Tiers", "Self-serve onboarding & enterprise SLA", "Pricing"),
        ),
        preferred_presets=("analytics-command-center", "minimal-modern", "workspace-rail", "premium-dark", "monogram-tiers"),
    ),
    "dashboard": CategoryMeta(
        key="dashboard",
        website_type="Analytics & Operations Dashboard",
        primary_purpose="Surface real-time KPIs, interactive charts, filtered tables, and team workflows cleanly.",
        target_audience="Operations managers, analysts, and internal teams",
        key_actions=("Monitor KPI metrics", "Inspect charts & cohorts", "Filter records & export"),
        domain_hint="console-metrics.app",
        nav_links=("Overview", "Analytics", "Reports", "Settings"),
        hero_headline="Real-time analytics clarity across every key metric.",
        hero_subcopy="Interactive charts, drill-down filters, and actionable activity logs built for daily decisions.",
        primary_cta="Open Dashboard",
        secondary_cta="Export Report",
        cards=(
            ("KPI Command Strip", "Live totals, delta indicators & alerts", "Metrics"),
            ("Trend & Breakdown Charts", "Time-series spline & category comparison", "Charts"),
            ("Filterable Data Table", "Saved views, role permissions & CSV export", "Records"),
        ),
        preferred_presets=("analytics-command-center", "workspace-rail", "premium-dark", "minimal-modern", "mobile-screens-trio"),
    ),
    "mobile_app": CategoryMeta(
        key="mobile_app",
        website_type="Mobile Application UI",
        primary_purpose="Deliver intuitive thumb-friendly mobile journeys, core daily actions, and seamless onboarding.",
        target_audience="iOS and Android users on the go",
        key_actions=("Complete quick onboarding", "Use primary app workflow", "Track live status & alerts"),
        domain_hint="mobile-companion.app",
        nav_links=("Home", "Explore", "Activity", "Profile"),
        hero_headline="Fluid mobile screens designed for effortless one-handed use.",
        hero_subcopy="Streamlined onboarding, persistent bottom tab navigation, and clear gesture-driven cards.",
        primary_cta="Explore App Flow",
        secondary_cta="View UI Screens",
        cards=(
            ("Onboarding & Welcome", "Focused value intro & fast sign-in", "Screen 01"),
            ("Core Activity Hub", "Interactive cards, live status & actions", "Screen 02"),
            ("Detail & Settings Flow", "Bottom sheet controls & user profile", "Screen 03"),
        ),
        preferred_presets=("mobile-screens-trio", "minimal-modern", "premium-dark", "action-concierge", "brand-direction-board"),
    ),
    "educational": CategoryMeta(
        key="educational",
        website_type="Student & Learning Portal",
        primary_purpose="Provide unified access to courses, schedules, assignments, announcements, and academic tracking.",
        target_audience="Students, instructors, and academic coordinators",
        key_actions=("Access enrolled courses", "Check assignments & grades", "View class schedule", "Message instructors"),
        domain_hint="horizon-campus.edu",
        nav_links=("Courses", "Assignments", "Schedule", "Grades"),
        hero_headline="Everything students need for courses, deadlines & grades.",
        hero_subcopy="Track upcoming lectures, submit coursework, and stay connected with faculty from one clean portal.",
        primary_cta="Open Student Hub",
        secondary_cta="View Course Catalog",
        cards=(
            ("CS-301 · Applied AI Systems", "Next lecture: Tue 10:00 AM", "88% Progress"),
            ("Weekly Assignment Due", "System Design Lab · 2 days left", "Submit"),
            ("Academic Standing", "GPA 3.84 · 18 Credits Active", "Term Overview"),
        ),
        preferred_presets=("minimal-modern", "organic-natural", "contemporary-bold", "luxury-editorial", "premium-dark"),
    ),
    "healthcare": CategoryMeta(
        key="healthcare",
        website_type="Healthcare & Clinic Portal",
        primary_purpose="Build patient trust, introduce specialists, and simplify appointment booking.",
        target_audience="Patients seeking reliable medical care and easy scheduling",
        key_actions=("Find a specialist", "Book clinic or video visit", "Access patient records"),
        domain_hint="haven-health.clinic",
        nav_links=("Services", "Doctors", "Appointments", "Patient Portal"),
        hero_headline="Compassionate specialist care with effortless online booking.",
        hero_subcopy="Board-certified physicians, transparent care plans, and same-week clinic or telehealth visits.",
        primary_cta="Book Appointment",
        secondary_cta="Find a Doctor",
        cards=(
            ("Primary & Family Care", "Same-week visits & wellness exams", "Available"),
            ("Specialist Consultations", "Cardiology, dental & dermatology", "18 Doctors"),
            ("Patient Portal Access", "Lab results, refills & messaging", "HIPAA Safe"),
        ),
        preferred_presets=("organic-natural", "minimal-modern", "luxury-editorial", "contemporary-bold", "premium-dark"),
    ),
    "real_estate": CategoryMeta(
        key="real_estate",
        website_type="Real Estate Listing Portal",
        primary_purpose="Present high-value residential listings with neighborhood insights and private tour scheduling.",
        target_audience="Homebuyers, renters, and property investors",
        key_actions=("Search verified listings", "Filter by neighborhood & budget", "Schedule property tour"),
        domain_hint="hearthstone-estates.co",
        nav_links=("Buy", "Rent", "Neighborhoods", "Book Tour"),
        hero_headline="Architectural homes curated across sought-after neighborhoods.",
        hero_subcopy="Verified listings, transparent pricing guidance, and instant private viewing requests.",
        primary_cta="Explore Listings",
        secondary_cta="Schedule Viewing",
        cards=(
            ("Maplecrest Residence", "4 Bed · 3.5 Bath · Courtyard", "$1.25M"),
            ("Harborview Loft", "2 Bed · Skyline Terrace", "$780,000"),
            ("Private Virtual Tours", "Schedule live agent walkthroughs", "Daily Slots"),
        ),
        preferred_presets=("luxury-editorial", "minimal-modern", "organic-natural", "premium-dark", "contemporary-bold"),
    ),
    "agency": CategoryMeta(
        key="agency",
        website_type="Creative Agency Website",
        primary_purpose="Showcase flagship client transformations, capabilities, and capture project consultations.",
        target_audience="Marketing directors, founders, and enterprise brands",
        key_actions=("Inspect case studies", "Explore studio services", "Start a project brief"),
        domain_hint="monograph-studio.co",
        nav_links=("Work", "Services", "Culture", "Start Project"),
        hero_headline="Digital flagship websites for ambitious category leaders.",
        hero_subcopy="Brand architecture, editorial craft, and measurable conversion engineering.",
        primary_cta="Start a Project",
        secondary_cta="View Work",
        cards=(
            ("3.4x Conversion Growth", "Global ecommerce relaunch", "Retail"),
            ("Complete Brand System", "Identity & web flagship build", "B2B Tech"),
            ("Senior Partner Pods", "Strategy through launch QA", "Retainer"),
        ),
        preferred_presets=("contemporary-bold", "luxury-editorial", "premium-dark", "minimal-modern", "organic-natural"),
    ),
    "business": CategoryMeta(
        key="business",
        website_type="Business Website",
        primary_purpose="Build institutional credibility, explain core services, and capture client consultations.",
        target_audience="Prospective business clients and corporate decision-makers",
        key_actions=("Review core services", "Inspect client proof", "Request consultation"),
        domain_hint="northbridge-group.com",
        nav_links=("Services", "Solutions", "Clients", "Contact"),
        hero_headline="Trusted expertise and clear solutions tailored to growth.",
        hero_subcopy="Structured advisory, reliable delivery, and direct consultation scheduling.",
        primary_cta="Request Proposal",
        secondary_cta="Our Services",
        cards=(
            ("Strategic Advisory", "Clarity roadmap & execution plan", "Core"),
            ("Client Delivery Hub", "Dedicated milestones & reporting", "Tracked"),
            ("Enterprise Support", "Responsive SLAs & onboarding", "24/7"),
        ),
        preferred_presets=("minimal-modern", "luxury-editorial", "contemporary-bold", "organic-natural", "premium-dark"),
    ),
}


@dataclass(frozen=True)
class LayoutPreset:
    slug: str
    name: str
    visual_style: str
    layout_architecture: str
    fit_reason: str
    suitability_hook: str
    style_keywords: tuple[str, ...]
    layout_blueprint: tuple[str, ...]
    style_tags: tuple[str, ...]
    primary_hex: str
    secondary_hex: str
    accent_hex: str
    background_hex: str
    text_hex: str
    mood_explanation: str
    heading_font: str
    body_font: str
    pairing_rationale: str
    batch: int


_LAYOUT_PRESETS: tuple[LayoutPreset, ...] = (
    # Batch 1 — 5 GENUINELY DIFFERENT UI ARCHITECTURES & VISUAL IDENTITIES
    LayoutPreset(
        slug="luxury-editorial",
        name="Luxury Editorial",
        visual_style="Editorial Split Hero & Warm Print Hierarchy",
        layout_architecture="split_editorial",
        fit_reason="Pairs sophisticated serif typography with curated imagery and high-trust pacing.",
        suitability_hook="Ideal when refined craftsmanship, warmth, and credibility drive visitor conversion.",
        style_keywords=("luxury", "premium", "elegant", "editorial", "warm", "classic", "refined", "boutique", "hospitality"),
        layout_blueprint=("Editorial Nav Bar", "55/45 Asymmetric Serif Hero", "Curated Dual Showcase", "Minimal Footer"),
        style_tags=("editorial", "luxury", "warm"),
        primary_hex="#6D1F35",
        secondary_hex="#EEE5D8",
        accent_hex="#9E3B56",
        background_hex="#FAF6F0",
        text_hex="#1A1615",
        mood_explanation="Warm ivory paper paired with rich burgundy anchors.",
        heading_font="Playfair Display",
        body_font="DM Sans",
        pairing_rationale="Editorial serif headings balanced with calm UI sans body copy.",
        batch=1,
    ),
    LayoutPreset(
        slug="minimal-modern",
        name="Minimal Modern",
        visual_style="Clean Centered Hierarchy & Generous Whitespace",
        layout_architecture="minimal_clean",
        fit_reason="Prioritizes effortless scanning, clear navigation links, and uncluttered readability.",
        suitability_hook="Works cleanly when visitors need fast comprehension with zero visual friction.",
        style_keywords=("minimal", "minimalist", "clean", "simple", "modern", "clear", "sleek", "fast", "professional"),
        layout_blueprint=("Hairline Top Nav", "Centered Statement Hero", "Category Filter Bar", "Symmetrical 3-Column Grid"),
        style_tags=("minimal", "clean", "airy"),
        primary_hex="#1E3A5F",
        secondary_hex="#F1F5F9",
        accent_hex="#2563EB",
        background_hex="#FFFFFF",
        text_hex="#0F172A",
        mood_explanation="Pure white canvas with deep slate ink and crisp blue actions.",
        heading_font="Plus Jakarta Sans",
        body_font="Inter",
        pairing_rationale="Precision geometric sans-serif hierarchy across desktop and mobile.",
        batch=1,
    ),
    LayoutPreset(
        slug="organic-natural",
        name="Organic Natural",
        visual_style="Warm Bento Mosaic & Approachable Botanical Tones",
        layout_architecture="bento_mosaic",
        fit_reason="Arranges key offerings into warm rounded bento tiles for friendly exploration.",
        suitability_hook="Strong choice when approachability, human warmth, and local trust matter most.",
        style_keywords=("organic", "natural", "warm", "friendly", "earthy", "wellness", "artisan", "craft", "community"),
        layout_blueprint=("Rounded Pill Navbar", "Staggered Bento Mosaic Hero", "Metric Highlights", "Warm Action Strip"),
        style_tags=("organic", "bento", "approachable"),
        primary_hex="#1B4332",
        secondary_hex="#ECFDF5",
        accent_hex="#B45309",
        background_hex="#F9FBF7",
        text_hex="#18231C",
        mood_explanation="Forest green and amber accents rooted in calm organic warmth.",
        heading_font="Fraunces",
        body_font="DM Sans",
        pairing_rationale="Soft expressive serif headers paired with crisp geometric UI copy.",
        batch=1,
    ),
    LayoutPreset(
        slug="contemporary-bold",
        name="Contemporary Bold",
        visual_style="High-Impact Asymmetric Statement & Contrast Band",
        layout_architecture="asymmetric_bold",
        fit_reason="Commands attention upfront with bold headlines, accent stripes, and proof metrics.",
        suitability_hook="Best fit when strong brand differentiation and direct CTA energy lead the page.",
        style_keywords=("bold", "contemporary", "vibrant", "creative", "asymmetric", "energetic", "striking", "innovative"),
        layout_blueprint=("Statement Hero Banner", "Floating Metrics Bar", "Offset Feature Cards", "High-Contrast CTA Band"),
        style_tags=("bold", "asymmetric", "conversion"),
        primary_hex="#4338CA",
        secondary_hex="#EEF2FF",
        accent_hex="#F97316",
        background_hex="#FAFAFC",
        text_hex="#111827",
        mood_explanation="Vibrant indigo structure energized by crisp coral-orange focal buttons.",
        heading_font="Space Grotesk",
        body_font="Inter",
        pairing_rationale="Modern grotesk display impact balanced with clear interface body copy.",
        batch=1,
    ),
    LayoutPreset(
        slug="premium-dark",
        name="Premium Dark",
        visual_style="Immersive Dark Canvas & Framed Focal Stage",
        layout_architecture="immersive_dark",
        fit_reason="Elevates flagship photography or interactive UI inside a moody dark viewport.",
        suitability_hook="Delivers sleek executive polish for modern products, showrooms, or standout portfolios.",
        style_keywords=("dark", "immersive", "sleek", "tech", "premium", "luxury", "modern", "automotive", "futuristic"),
        layout_blueprint=("Dark Obsidian Nav", "Spotlight Framed Showcase", "Amber CTA Controls", "Horizontal Feature Dock"),
        style_tags=("dark", "immersive", "sleek"),
        primary_hex="#111827",
        secondary_hex="#1F2937",
        accent_hex="#F59E0B",
        background_hex="#0B0F17",
        text_hex="#F9FAFB",
        mood_explanation="Midnight obsidian stage amplifying luminous gold/amber focal points.",
        heading_font="Syne",
        body_font="Inter",
        pairing_rationale="High-contrast studio display font built for dark UI readability.",
        batch=1,
    ),
    # Batch 2 — 5 MORE DISTINCT LAYOUT ARCHITECTURES FOR SHOW MORE
    LayoutPreset(
        slug="workspace-rail",
        name="Sidebar Workspace",
        visual_style="Fixed Left Navigation Rail & Modular Content Hub",
        layout_architecture="sidebar_rail",
        fit_reason="Organizes multi-page navigation and live task cards cleanly in one dashboard shell.",
        suitability_hook="Exceptional for portals, SaaS hubs, and catalog-heavy user workflows.",
        style_keywords=("portal", "dashboard", "workspace", "organized", "student", "saas", "functional"),
        layout_blueprint=("Left Sidebar Menu", "Top Search Header", "Status KPI Strip", "Modular 3-Card Feed"),
        style_tags=("portal", "sidebar", "structured"),
        primary_hex="#0F4C5C",
        secondary_hex="#E0F2FE",
        accent_hex="#0284C7",
        background_hex="#F8FAFC",
        text_hex="#0C222B",
        mood_explanation="Oceanic slate teal clarity designed for repeated daily utility.",
        heading_font="Outfit",
        body_font="Inter",
        pairing_rationale="Crisp utility sans keeping dense labels effortless to scan.",
        batch=2,
    ),
    LayoutPreset(
        slug="magazine-masthead",
        name="Editorial Magazine",
        visual_style="Masthead Publication Grid & Numbered Index",
        layout_architecture="magazine_masthead",
        fit_reason="Highlights featured stories alongside a structured index of offerings.",
        suitability_hook="Strong match when content depth, case studies, or rich media storytelling shine.",
        style_keywords=("story", "magazine", "content", "blog", "showcase", "editorial", "creative"),
        layout_blueprint=("Publication Masthead", "Lead Story Feature", "Numbered Sidebar List", "3-Column Index"),
        style_tags=("magazine", "editorial", "gallery"),
        primary_hex="#7C2D12",
        secondary_hex="#FFF7ED",
        accent_hex="#EA580C",
        background_hex="#FFFDF9",
        text_hex="#271914",
        mood_explanation="Warm terracotta accents on sunlit archival cream.",
        heading_font="Newsreader",
        body_font="DM Sans",
        pairing_rationale="Newspaper serif rhythm paired with compact geometric tags.",
        batch=2,
    ),
    LayoutPreset(
        slug="action-concierge",
        name="Interactive Booking Front",
        visual_style="Conversion Hero Paired with Live Action Widget",
        layout_architecture="action_widget",
        fit_reason="Places the booking, order, or inquiry form right in the opening hero screen.",
        suitability_hook="Maximizes immediate visitor bookings and leads without extra clicks.",
        style_keywords=("booking", "reservation", "appointment", "form", "conversion", "interactive", "quick"),
        layout_blueprint=("Utility Top Bar", "Split Hero + Action Form", "Verified Proof Strip", "Offering Cards"),
        style_tags=("conversion", "widget", "interactive"),
        primary_hex="#065F46",
        secondary_hex="#D1FAE5",
        accent_hex="#059669",
        background_hex="#F8FAFC",
        text_hex="#064E3B",
        mood_explanation="Trustworthy emerald palette tuned for confident form completion.",
        heading_font="Manrope",
        body_font="Inter",
        pairing_rationale="Approachable modern sans optimized for form clarity and trust.",
        batch=2,
    ),
    LayoutPreset(
        slug="panorama-showcase",
        name="Panorama Showcase",
        visual_style="Wide Horizontal Gallery Stage with Flanking Previews",
        layout_architecture="panorama_gallery",
        fit_reason="Spots visual collections in a panoramic strip with seamless category navigation.",
        suitability_hook="Tailored for photography, food galleries, retail lookbooks, and property visuals.",
        style_keywords=("gallery", "visual", "images", "photos", "lookbook", "panorama", "showcase"),
        layout_blueprint=("Minimal Nav", "Wide Center Stage + Peeks", "Overlay Action Pill", "2-Column Summary"),
        style_tags=("gallery", "panorama", "visual"),
        primary_hex="#27272A",
        secondary_hex="#F4F4F5",
        accent_hex="#E11D48",
        background_hex="#FAFAFA",
        text_hex="#18181B",
        mood_explanation="Neutral gallery stone framing photography alongside crisp rose CTAs.",
        heading_font="Cormorant Garamond",
        body_font="Plus Jakarta Sans",
        pairing_rationale="Refined architectural display serif framed cleanly by geometric UI labels.",
        batch=2,
    ),
    LayoutPreset(
        slug="monogram-tiers",
        name="Structured Tier Matrix",
        visual_style="Focused Intro & Highlighted 3-Column Comparison Grid",
        layout_architecture="monogram_tiers",
        fit_reason="Compares packages, services, or product tiers cleanly for fast decision-making.",
        suitability_hook="Effective when visitors evaluate service packages, memberships, or plans.",
        style_keywords=("pricing", "plans", "packages", "tiers", "transparent", "structured", "professional"),
        layout_blueprint=("Top Pill Nav", "Focused Value Hero", "Highlighted 3-Tier Cards", "Trust Consultation Strip"),
        style_tags=("tiers", "structured", "transparent"),
        primary_hex="#1E1B4B",
        secondary_hex="#E0E7FF",
        accent_hex="#4F46E5",
        background_hex="#FFFFFF",
        text_hex="#1E1B4B",
        mood_explanation="Deep midnight indigo anchoring clear featured selection highlights.",
        heading_font="Sora",
        body_font="Inter",
        pairing_rationale="High-clarity modern display sans ideal for structured comparison grids.",
        batch=2,
    ),
    # Batch 3 — SPECIALIZED SCREEN & SYSTEM ARCHITECTURES (E-Commerce, Dashboard, Mobile App, Moodboard)
    LayoutPreset(
        slug="catalog-filter-grid",
        name="Category & Filter Grid",
        visual_style="Faceted Left Filter Rail & Structured 2x2 Discovery Grid",
        layout_architecture="catalog_filter_grid",
        fit_reason="Lets shoppers or users filter items rapidly by attributes, tags, and live availability.",
        suitability_hook="Essential when visitors browse multi-item catalogs, directories, or filtered collections.",
        style_keywords=("catalog", "filter", "search", "ecommerce", "inventory", "collection", "sort", "shop"),
        layout_blueprint=("Search & Sort Bar", "Left Facet Filters", "4-Item Responsive Grid", "Quick Action Bar"),
        style_tags=("catalog", "filterable", "commerce"),
        primary_hex="#1E293B",
        secondary_hex="#F1F5F9",
        accent_hex="#D97706",
        background_hex="#FFFFFF",
        text_hex="#0F172A",
        mood_explanation="High-contrast neutral slate keeping product imagery and availability tags legible.",
        heading_font="Plus Jakarta Sans",
        body_font="Inter",
        pairing_rationale="Compact UI geometric sans built for price labels, tags, and filter controls.",
        batch=3,
    ),
    LayoutPreset(
        slug="product-detail-showcase",
        name="Focused Detail View",
        visual_style="Split Gallery Frame with Attribute Pickers & Conversion Rail",
        layout_architecture="product_detail",
        fit_reason="Highlights single-item photography alongside clear specs, variants, reviews, and primary CTA.",
        suitability_hook="Drives confident item selection, booking customization, and cart conversion.",
        style_keywords=("product detail", "gallery", "reviews", "variant", "specs", "cart", "checkout", "detail"),
        layout_blueprint=("Gallery + Thumbnails", "Title & Review Score", "Option Pickers & Specs", "Primary Action CTA"),
        style_tags=("product", "detail", "conversion"),
        primary_hex="#4A2545",
        secondary_hex="#F6EFF5",
        accent_hex="#BE185D",
        background_hex="#FFFDFE",
        text_hex="#1F121D",
        mood_explanation="Refined plum frame paired with crisp rose-berry call-to-action highlights.",
        heading_font="Cormorant Garamond",
        body_font="DM Sans",
        pairing_rationale="Editorial detail headings balanced with ultra-clear attribute labels.",
        batch=3,
    ),
    LayoutPreset(
        slug="analytics-command-center",
        name="Analytics Command Hub",
        visual_style="KPI Metric Strip, Trend Charts & Live Data Workspace",
        layout_architecture="analytics_dashboard",
        fit_reason="Transforms dense operational metrics into scannable KPI tiles, spline charts, and tables.",
        suitability_hook="Purpose-built for SaaS platforms, analytics portals, admin hubs, and tracking tools.",
        style_keywords=("dashboard", "analytics", "charts", "metrics", "kpi", "reporting", "admin", "portal", "saas"),
        layout_blueprint=("Dark App Nav Rail", "KPI Summary Strip", "Spline Trend Chart Panel", "Live Records Table"),
        style_tags=("dashboard", "analytics", "data-ui"),
        primary_hex="#0F172A",
        secondary_hex="#EFF6FF",
        accent_hex="#0284C7",
        background_hex="#F8FAFC",
        text_hex="#0F172A",
        mood_explanation="Crisp analytical slate and cerulean accents engineered for chart legibility.",
        heading_font="Space Grotesk",
        body_font="Inter",
        pairing_rationale="Tabular geometric numerals paired with clean UI labels.",
        batch=3,
    ),
    LayoutPreset(
        slug="mobile-screens-trio",
        name="Mobile Experience Flow",
        visual_style="3-Screen Responsive Mobile UI Journey & Bottom Navigation",
        layout_architecture="mobile_app_frames",
        fit_reason="Demonstrates onboarding, main feed, and interactive action sheets sized for thumb reach.",
        suitability_hook="Critical whenever mobile shopping, iOS/Android screens, or responsive journeys lead.",
        style_keywords=("mobile", "ios", "android", "app", "responsive", "screens", "touch", "checkout"),
        layout_blueprint=("Screen 1: Welcome/Entry", "Screen 2: Core Feed UI", "Screen 3: Action Detail", "Bottom Tab Dock"),
        style_tags=("mobile", "app-flow", "responsive"),
        primary_hex="#0F766E",
        secondary_hex="#CCFBF1",
        accent_hex="#EA580C",
        background_hex="#F4FBF9",
        text_hex="#132A27",
        mood_explanation="Modern teal framing paired with high-visibility warm coral mobile action pills.",
        heading_font="Outfit",
        body_font="Inter",
        pairing_rationale="Friendly rounded display headers tuned for mobile viewports.",
        batch=3,
    ),
    LayoutPreset(
        slug="brand-direction-board",
        name="Visual Brand System",
        visual_style="Identity Moodboard with Typography Specimen, Palette & UI Kit",
        layout_architecture="brand_moodboard",
        fit_reason="Aligns stakeholders upfront on typography voice, exact hex tokens, and UI button style.",
        suitability_hook="Clarifies subjective visual expectations early before building every inner page.",
        style_keywords=("brand", "moodboard", "identity", "palette", "typography", "aesthetic", "style"),
        layout_blueprint=("Typography Specimen", "5-Swatch Color Board", "Component & CTA Tokens", "Visual Mood Grid"),
        style_tags=("branding", "moodboard", "design-system"),
        primary_hex="#312E81",
        secondary_hex="#F5F3FF",
        accent_hex="#D946EF",
        background_hex="#FDFCFE",
        text_hex="#1E1B4B",
        mood_explanation="Expressive studio indigo energized with bright magenta accent tokens.",
        heading_font="Playfair Display",
        body_font="Plus Jakarta Sans",
        pairing_rationale="Contrasts expressive display serif character against systematic UI sans tokens.",
        batch=3,
    ),
)

_PRESETS_BY_SLUG: dict[str, LayoutPreset] = {p.slug: p for p in _LAYOUT_PRESETS}
_PRESETS_BY_ROLE: dict[str, LayoutPreset] = {p.layout_architecture: p for p in _LAYOUT_PRESETS}


def extract_requested_sections(text: str, category: CategoryMeta) -> tuple[str, ...]:
    """Extract client-mentioned page/section names so mockups reflect actual requested features."""
    lowered = (text or "").lower()
    detected: list[str] = []
    keyword_map = (
        ("menu", "Menu"),
        ("reservation", "Reservations"),
        ("booking", "Booking"),
        ("appointment", "Appointments"),
        ("gallery", "Gallery"),
        ("portfolio", "Portfolio"),
        ("case stud", "Case Studies"),
        ("catalog", "Catalog"),
        ("shop", "Shop"),
        ("cart", "Cart"),
        ("checkout", "Checkout"),
        ("pricing", "Pricing"),
        ("inventory", "Inventory"),
        ("test drive", "Test Drive"),
        ("financing", "Financing"),
        ("course", "Courses"),
        ("assignment", "Assignments"),
        ("grade", "Grades"),
        ("schedule", "Schedule"),
        ("doctor", "Doctors"),
        ("patient", "Patient Portal"),
        ("listing", "Listings"),
        ("about", "About"),
        ("blog", "Blog"),
        ("review", "Reviews"),
        ("testimonial", "Reviews"),
        ("wishlist", "Wishlist"),
        ("filter", "Filters"),
        ("search", "Search"),
        ("analytic", "Analytics"),
        ("chart", "Charts"),
        ("report", "Reports"),
        ("profile", "Profile"),
        ("notification", "Alerts"),
        ("onboarding", "Onboarding"),
        ("dashboard", "Dashboard"),
        ("contact", "Contact"),
    )
    for needle, label in keyword_map:
        if needle in lowered and label not in detected:
            detected.append(label)
        if len(detected) >= 4:
            break
    for default_link in category.nav_links:
        if len(detected) >= 4:
            break
        if default_link not in detected:
            detected.append(default_link)
    return tuple(detected[:4])


def detect_website_category(
    text: str,
    intelligence: WebsiteDesignIntelligence | None = None,
) -> CategoryMeta:
    """Detect the closest curated website category strictly from client text or intelligence."""
    combined = text or ""
    if intelligence is not None:
        combined = f"{intelligence.website_type} {intelligence.primary_purpose} {combined}"
    lowered = combined.lower()
    for pattern, key in _CATEGORY_PATTERNS:
        if re.search(pattern, lowered):
            return _CATEGORIES[key]
    return _CATEGORIES["business"]


def _rank_presets_for_message(
    presets: list[LayoutPreset],
    text: str,
    category: CategoryMeta,
) -> list[tuple[LayoutPreset, int]]:
    """Dynamically rank designs by relevance to category suitability and client style keywords."""
    lowered = (text or "").lower()
    pref_order = {
        slug: (len(category.preferred_presets) - idx) * 6
        for idx, slug in enumerate(category.preferred_presets)
    }
    pref_rank_map = {slug: idx for idx, slug in enumerate(category.preferred_presets)}
    scored: list[tuple[int, int, int, LayoutPreset]] = []

    for idx, preset in enumerate(presets):
        score = 68 + pref_order.get(preset.slug, 0)
        for kw in preset.style_keywords:
            if re.search(rf"\b{re.escape(kw)}\b", lowered):
                score += 9
        scored.append((-score, pref_rank_map.get(preset.slug, 99), idx, preset))

    scored.sort(key=lambda item: (item[0], item[1], item[2]))
    return [(preset, min(99, max(70, -neg_score))) for neg_score, _pr, _idx, preset in scored]


def resolve_template_key(category_key: str, variant_slug: str) -> str:
    return f"{category_key}/{variant_slug}"


def parse_template_key(template_key: str) -> tuple[str, str]:
    clean = template_key.strip().strip("/")
    if "/" in clean:
        cat, slug = clean.split("/", 1)
        if cat in _CATEGORIES:
            return cat, slug.removesuffix(".svg")
    return "business", _LAYOUT_PRESETS[0].slug


def _preset_by_slug(slug: str) -> LayoutPreset:
    if slug in _PRESETS_BY_SLUG:
        return _PRESETS_BY_SLUG[slug]
    seed = int(hashlib.sha256(slug.encode("utf-8")).hexdigest()[:6], 16)
    return _LAYOUT_PRESETS[seed % len(_LAYOUT_PRESETS)]


def template_image_url(category_key: str, variant_slug: str) -> str:
    return f"/design-templates/{category_key}/{variant_slug}.svg"


_COLOR_MOOD_PRESETS: dict[str, tuple[str, str, str, str, str]] = {
    "sage": ("#2F5249", "#EDF3F0", "#6B8E78", "#FAFBF9", "#182420"),
    "emerald": ("#065F46", "#ECFDF5", "#10B981", "#F8FCFA", "#064E3B"),
    "forest": ("#1B4332", "#EDF6F0", "#B45309", "#F9FBF8", "#16241B"),
    "teal": ("#0F766E", "#F0FDFA", "#F59E0B", "#F9FEFD", "#132A27"),
    "navy": ("#1E3A5F", "#EFF6FF", "#2563EB", "#FFFFFF", "#0F172A"),
    "blue": ("#1D4ED8", "#EFF6FF", "#0EA5E9", "#F8FAFC", "#0F172A"),
    "burgundy": ("#6D1F35", "#F7EEF0", "#9E3B56", "#FCF9F6", "#1A1615"),
    "terracotta": ("#7C2D12", "#FFF7ED", "#EA580C", "#FFFDF9", "#271914"),
    "gold": ("#78350F", "#FEFCE8", "#D97706", "#FFFDF7", "#1C1917"),
    "rose": ("#9D174D", "#FDF2F8", "#DB2777", "#FFFDFE", "#27131D"),
    "purple": ("#4C1D95", "#F5F3FF", "#7C3AED", "#FDFCFE", "#1E1B4B"),
    "indigo": ("#312E81", "#EEF2FF", "#4F46E5", "#FAFAFC", "#1E1B4B"),
}

_TOPIC_STOPWORDS = {
    "i", "we", "need", "want", "looking", "for", "a", "an", "the", "with", "and",
    "to", "of", "on", "in", "that", "which", "would", "should", "must", "build",
    "create", "design", "develop", "website", "site", "web", "app", "application",
    "platform", "system", "portal", "project", "please", "modern", "clean",
    "professional", "attractive", "nice", "simple", "good", "new", "online",
}


def preset_for_role(role_or_slug: str, fallback_idx: int = 0) -> LayoutPreset:
    """Resolve a screen/layout role or preset slug onto a known LayoutPreset."""
    cleaned = (role_or_slug or "").strip().lower().replace("-", "_")
    if cleaned in _PRESETS_BY_ROLE:
        return _PRESETS_BY_ROLE[cleaned]
    slug_try = (role_or_slug or "").strip().lower().replace("_", "-")
    if slug_try in _PRESETS_BY_SLUG:
        return _PRESETS_BY_SLUG[slug_try]
    return _LAYOUT_PRESETS[fallback_idx % len(_LAYOUT_PRESETS)]


def detect_client_color_hints(text: str) -> tuple[str, str, str, str, str] | None:
    """Detect explicit hex codes or color keywords from the client message."""
    raw = text or ""
    hexes = re.findall(r"#[0-9A-Fa-f]{6}\b", raw)
    if len(hexes) >= 2:
        p_hex = hexes[0].upper()
        a_hex = hexes[1].upper()
        return (p_hex, "#F4F5F7", a_hex, "#FFFFFF", "#18181B")
    if len(hexes) == 1:
        p_hex = hexes[0].upper()
        return (p_hex, "#F4F5F7", p_hex, "#FFFFFF", "#18181B")
    lowered = raw.lower()
    for word, palette in _COLOR_MOOD_PRESETS.items():
        if re.search(rf"\b{re.escape(word)}\b", lowered):
            return palette
    return None


def _clean_feature_phrases(client_text: str) -> list[str]:
    """Extract readable feature/topic phrases directly from client wording."""
    raw = (client_text or "").strip()
    if not raw:
        return []
    candidates: list[str] = []
    segments = re.split(r"(?:[,;\n]|(?:\band\b|\bplus\b|\bwith\b|\bincluding\b))", raw, flags=re.IGNORECASE)
    for seg in segments:
        words = [
            w
            for w in re.findall(r"[A-Za-z0-9'-]+", seg)
            if w.lower() not in _TOPIC_STOPWORDS and len(w) > 1
        ]
        if 1 <= len(words) <= 4:
            phrase = " ".join(words).title()
            if len(phrase) >= 4 and phrase not in candidates:
                candidates.append(phrase)
        if len(candidates) >= 6:
            break
    return candidates


def _derive_domain_hint(client_text: str, category: CategoryMeta) -> str:
    words = [
        re.sub(r"[^a-z0-9]", "", w.lower())
        for w in (client_text or "").split()
    ]
    meaningful = [w for w in words if len(w) >= 3 and w not in _TOPIC_STOPWORDS][:2]
    if not meaningful:
        return category.domain_hint
    tld = (
        "app"
        if category.key in {"mobile_app", "dashboard", "saas"}
        else ("shop" if category.key == "ecommerce" else "studio")
    )
    return f"{'-'.join(meaningful)}.{tld}"


def extract_client_preview_data(
    client_text: str,
    category: CategoryMeta,
    *,
    extraction: Any | None = None,
    intelligence: WebsiteDesignIntelligence | None = None,
    headline_override: str | None = None,
    section_names_override: list[str] | tuple[str, ...] | None = None,
    card_subtitle_hint: str | None = None,
) -> dict[str, Any]:
    """Build project-specific UI mockup labels/cards from real client data instead of static filler."""
    nav_list: list[str] = []
    for raw_sec in section_names_override or ():
        s = str(raw_sec).strip()
        if s and s not in nav_list:
            nav_list.append(s[:18])
        if len(nav_list) >= 4:
            break

    req_cards: list[tuple[str, str, str]] = []
    if extraction is not None:
        reqs = getattr(extraction, "requirements", None) or []
        for req in reqs:
            cat = getattr(req, "category", "")
            status = getattr(req, "status", "")
            title = str(getattr(req, "title", "")).strip()
            if status in {"confirmed", "unclear"} and cat in {"features", "design", "constraints", "content"} and title:
                badge = "Confirmed" if status == "confirmed" else "Scope Item"
                ev = getattr(req, "evidence", None) or []
                sub = str(getattr(ev[0], "quote", "")).strip()[:36] if ev else "Requested project capability"
                if not any(existing[0].lower() == title.lower() for existing in req_cards):
                    req_cards.append((title[:26], sub or "Requested capability", badge))
                if len(nav_list) < 4 and len(title) <= 18 and title not in nav_list:
                    nav_list.append(title)
            if len(req_cards) >= 3:
                break

    if len(req_cards) < 3:
        for phrase in _clean_feature_phrases(client_text):
            if not any(c[0].lower() == phrase.lower() for c in req_cards):
                req_cards.append((phrase[:26], card_subtitle_hint or "Tailored client requirement", "Feature"))
            if len(nav_list) < 4 and len(phrase) <= 16 and phrase not in nav_list:
                nav_list.append(phrase)
            if len(req_cards) >= 3:
                break

    if len(nav_list) < 4:
        for sec in extract_requested_sections(client_text, category):
            if sec not in nav_list:
                nav_list.append(sec)
            if len(nav_list) >= 4:
                break

    for fallback_card in category.cards:
        if len(req_cards) >= 3:
            break
        req_cards.append(fallback_card)

    website_type = (
        intelligence.website_type.strip()
        if intelligence is not None and intelligence.website_type.strip()
        else category.website_type
    )
    raw_purpose = (
        intelligence.primary_purpose.strip()
        if intelligence is not None and intelligence.primary_purpose.strip()
        else ""
    )
    is_meaningful_client = len((client_text or "").strip()) >= 28
    if headline_override and headline_override.strip():
        hero_headline = headline_override.strip()[:64]
    elif raw_purpose and raw_purpose != category.primary_purpose:
        hero_headline = raw_purpose[:58]
    elif is_meaningful_client:
        phrases = _clean_feature_phrases(client_text)
        if phrases:
            hero_headline = f"{website_type} focused on {phrases[0].lower()}."[:58]
        else:
            hero_headline = f"{website_type} built for clarity & conversion."
    else:
        hero_headline = category.hero_headline

    if raw_purpose:
        hero_subcopy = raw_purpose[:92]
    elif is_meaningful_client:
        hero_subcopy = f"Structured experience featuring {', '.join(nav_list[:3]).lower()}."[:92]
    else:
        hero_subcopy = category.hero_subcopy

    return {
        "domainHint": _derive_domain_hint(client_text, category),
        "websiteType": website_type,
        "navLinks": nav_list[:4],
        "heroHeadline": hero_headline,
        "heroSubcopy": hero_subcopy,
        "primaryCta": category.primary_cta,
        "secondaryCta": category.secondary_cta,
        "cards": [
            {"title": t, "subtitle": s, "badge": b}
            for t, s, b in req_cards[:3]
        ],
    }


def _build_preview_spec(
    category: CategoryMeta,
    preset: LayoutPreset,
    nav_links: tuple[str, ...],
    *,
    client_text: str = "",
    extraction: Any | None = None,
    intelligence: WebsiteDesignIntelligence | None = None,
    headline_override: str | None = None,
) -> dict[str, Any]:
    spec = extract_client_preview_data(
        client_text,
        category,
        extraction=extraction,
        intelligence=intelligence,
        headline_override=headline_override,
        section_names_override=nav_links,
    )
    spec["layoutArchitecture"] = preset.layout_architecture
    return spec


def _concept_from_preset(
    *,
    preset: LayoutPreset,
    category: CategoryMeta,
    nav_links: tuple[str, ...],
    concept_id: str,
    project_id: str | None,
    report_version: int,
    batch_number: int,
    relevance_rank: int,
    relevance_score: int,
    name_override: str | None = None,
    client_text: str = "",
    extraction: Any | None = None,
    intelligence: WebsiteDesignIntelligence | None = None,
    palette_override: tuple[str, str, str, str, str] | None = None,
) -> DesignConcept:
    name = name_override or preset.name
    p_hex, s_hex, a_hex, b_hex, t_hex = palette_override or (
        preset.primary_hex,
        preset.secondary_hex,
        preset.accent_hex,
        preset.background_hex,
        preset.text_hex,
    )
    palette = ColorPaletteRecommendation(
        primary_hex=p_hex,
        secondary_hex=s_hex,
        accent_hex=a_hex,
        background_hex=b_hex,
        text_hex=t_hex,
        mood_explanation=preset.mood_explanation,
    )
    typography = TypographyRecommendation(
        heading_font=preset.heading_font,
        body_font=preset.body_font,
        pairing_rationale=preset.pairing_rationale,
    )
    preview = _build_preview_spec(
        category,
        preset,
        nav_links,
        client_text=client_text,
        extraction=extraction,
        intelligence=intelligence,
    )
    eff_type = preview["websiteType"]
    eff_nav = preview["navLinks"]
    eff_cards = preview["cards"]
    suitability = (
        f"Recommended for {eff_type}: {preset.suitability_hook} "
        f"Highlights {', '.join(eff_nav[:4])} cleanly."
    )
    notes = (
        f"{name} ({preset.layout_architecture}) UI showcase for {eff_type} — "
        f"sections: {', '.join(eff_nav)}; focus: {preview['heroHeadline']}"
    )
    snapshot = DesignConceptSpec(
        name=name,
        fit_reason=preset.fit_reason,
        layout_blueprint=list(preset.layout_blueprint),
        color_palette=palette.model_copy(deep=True),
        typography=typography.model_copy(deep=True),
        style_tags=list(preset.style_tags),
        prompt_or_template_notes=notes,
    )
    t_key = resolve_template_key(category.key, preset.slug)
    img_url = (
        f"/projects/{project_id}/designs/{concept_id}/image"
        if project_id
        else template_image_url(category.key, preset.slug)
    )
    card_summary = ", ".join(c["title"] for c in eff_cards[:2]) or "core features"
    return DesignConcept(
        concept_id=concept_id,
        project_id=project_id,
        report_version=report_version,
        batch_number=batch_number,
        name=name,
        fit_reason=preset.fit_reason,
        layout_blueprint=list(preset.layout_blueprint),
        color_palette=palette,
        typography=typography,
        style_tags=list(preset.style_tags),
        prompt_or_template_notes=notes,
        ai_generated_snapshot=snapshot,
        image_prompt=(
            f"Clean UI showcase for {eff_type} ({preset.layout_architecture}), "
            f"'{name}' visual direction ({preset.visual_style}), sections: {', '.join(eff_nav)}, "
            f"featuring {card_summary}, palette {p_hex} and {a_hex} on {b_hex}. "
            f"Crisp high-resolution product UI mockup."
        ),
        image_status="generated",
        image_url=img_url,
        thumbnail_url=f"{img_url}?variant=thumb",
        image_mime_type="image/svg+xml",
        image_generator_model=f"curated_template:{t_key}",
        image_source="curated_template",
        is_curated_template=True,
        template_key=t_key,
        ai_image_state="queued",
        design_category=eff_type,
        layout_architecture=preset.layout_architecture,
        visual_style_summary=preset.visual_style,
        why_it_suits=suitability,
        relevance_rank=relevance_rank,
        relevance_score=relevance_score,
        preview_spec=preview,
        origin="ai_suggestion",
    )


def build_curated_design_suite(
    text: str,
    *,
    project_id: str | None = None,
    report_version: int = 1,
    extraction: Any | None = None,
) -> DesignSuite:
    """Build an immediate, smart-ranked 5-concept DesignSuite across 5 distinct screen architectures."""
    category = detect_website_category(text)
    nav_links = extract_requested_sections(text, category)
    preferred_slugs = set(category.preferred_presets)
    preferred_pool = [p for p in _LAYOUT_PRESETS if p.slug in preferred_slugs]
    remaining_pool = [p for p in _LAYOUT_PRESETS if p.slug not in preferred_slugs]
    ranked_pref = _rank_presets_for_message(preferred_pool, text, category)
    ranked_rest = _rank_presets_for_message(remaining_pool, text, category)

    ordered_unique: list[tuple[LayoutPreset, int]] = []
    seen_archs: set[str] = set()
    for preset, score in [*ranked_pref, *ranked_rest]:
        if preset.layout_architecture in seen_archs:
            continue
        seen_archs.add(preset.layout_architecture)
        ordered_unique.append((preset, score))
        if len(ordered_unique) >= 5:
            break

    lead_preset = ordered_unique[0][0]
    color_hint = detect_client_color_hints(text)
    p_hex, s_hex, a_hex, b_hex, t_hex = color_hint or (
        lead_preset.primary_hex,
        lead_preset.secondary_hex,
        lead_preset.accent_hex,
        lead_preset.background_hex,
        lead_preset.text_hex,
    )

    intelligence = WebsiteDesignIntelligence(
        website_type=category.website_type,
        primary_purpose=category.primary_purpose,
        target_audience=category.target_audience,
        key_user_actions=list(nav_links),
        origin="ai_suggestion",
    )
    recommendations = DesignRecommendations(
        layout_structure=list(lead_preset.layout_blueprint),
        color_palette=ColorPaletteRecommendation(
            primary_hex=p_hex,
            secondary_hex=s_hex,
            accent_hex=a_hex,
            background_hex=b_hex,
            text_hex=t_hex,
            mood_explanation=lead_preset.mood_explanation,
        ),
        typography=TypographyRecommendation(
            heading_font=lead_preset.heading_font,
            body_font=lead_preset.body_font,
            pairing_rationale=lead_preset.pairing_rationale,
        ),
        visual_style_direction=(
            f"Tailored {category.website_type.lower()} anchored by {lead_preset.name} styling "
            f"for {category.target_audience.lower()}."
        ),
        ui_components_to_prioritize=[
            f"Navigation ({', '.join(nav_links)})",
            f"Primary '{category.primary_cta}' CTA",
            "Project-Specific Feature Modules",
        ],
        origin="ai_suggestion",
    )
    concepts = [
        _concept_from_preset(
            preset=preset,
            category=category,
            nav_links=nav_links,
            concept_id=f"concept_{idx}",
            project_id=project_id,
            report_version=report_version,
            batch_number=1,
            relevance_rank=idx,
            relevance_score=rel_score,
            client_text=text,
            extraction=extraction,
            intelligence=intelligence,
            palette_override=color_hint if idx == 1 else None,
        )
        for idx, (preset, rel_score) in enumerate(ordered_unique[:5], start=1)
    ]
    return DesignSuite(
        intelligence=intelligence,
        recommendations=recommendations,
        concepts=concepts,
    )


def build_more_curated_concepts(
    existing_suite: DesignSuite,
    *,
    client_text: str = "",
    project_id: str | None = None,
    report_version: int = 1,
    count: int = 5,
    batch_number: int = 2,
    extraction: Any | None = None,
) -> list[DesignConcept]:
    """Generate distinct non-repeating curated concepts with unseen layout architectures."""
    category = detect_website_category(client_text, existing_suite.intelligence)
    nav_links = extract_requested_sections(client_text, category)
    existing_ids = {c.concept_id for c in existing_suite.concepts}
    existing_names = {" ".join(c.name.split()).lower() for c in existing_suite.concepts}
    existing_layouts = {c.layout_architecture for c in existing_suite.concepts if c.layout_architecture}
    existing_templates = {c.template_key for c in existing_suite.concepts if c.template_key}

    unseen = [
        p
        for p in _LAYOUT_PRESETS
        if p.layout_architecture not in existing_layouts
        and resolve_template_key(category.key, p.slug) not in existing_templates
    ]
    fallback_pool = [p for p in _LAYOUT_PRESETS if p not in unseen]
    ranked_unseen = _rank_presets_for_message(unseen, client_text, category)
    ranked_fallback = _rank_presets_for_message(fallback_pool, client_text, category)
    ordered = ranked_unseen + ranked_fallback

    results: list[DesignConcept] = []
    idx_counter = len(existing_suite.concepts) + 1
    rank_start = len(existing_suite.concepts) + 1
    for preset, rel_score in ordered:
        if len(results) >= count:
            break
        while f"concept_{idx_counter}" in existing_ids:
            idx_counter += 1
        cid = f"concept_{idx_counter}"
        existing_ids.add(cid)

        candidate_name = preset.name
        if " ".join(candidate_name.split()).lower() in existing_names:
            candidate_name = f"{preset.name} Edition {batch_number}.{len(results) + 1}"
        existing_names.add(" ".join(candidate_name.split()).lower())

        results.append(
            _concept_from_preset(
                preset=preset,
                category=category,
                nav_links=nav_links,
                concept_id=cid,
                project_id=project_id,
                report_version=report_version,
                batch_number=batch_number,
                relevance_rank=rank_start + len(results),
                relevance_score=max(60, rel_score - (batch_number * 4)),
                name_override=candidate_name,
                client_text=client_text,
                extraction=extraction,
                intelligence=existing_suite.intelligence,
            )
        )
    return results


def attach_curated_templates(
    suite: DesignSuite,
    *,
    client_text: str = "",
    offset: int = 0,
    extraction: Any | None = None,
) -> DesignSuite:
    """Attach distinct screen architectures & client-specific preview specs to AI concepts."""
    category = detect_website_category(client_text, suite.intelligence)
    nav_links = extract_requested_sections(client_text, category)
    preferred_slugs = set(category.preferred_presets)
    ranked_pool = [
        p
        for p, _s in (
            _rank_presets_for_message([p for p in _LAYOUT_PRESETS if p.slug in preferred_slugs], client_text, category)
            + _rank_presets_for_message([p for p in _LAYOUT_PRESETS if p.slug not in preferred_slugs], client_text, category)
        )
    ]

    updated: list[DesignConcept] = []
    for idx, concept in enumerate(suite.concepts):
        if concept.image_status == "generated" and concept.image_path:
            updated.append(concept)
            continue
        preset = (
            preset_for_role(concept.layout_architecture, idx + offset)
            if concept.layout_architecture
            else ranked_pool[(idx + offset) % len(ranked_pool)]
        )
        t_key = concept.template_key or resolve_template_key(category.key, preset.slug)
        t_cat, t_slug = parse_template_key(t_key)
        img_url = (
            f"/projects/{concept.project_id}/designs/{concept.concept_id}/image"
            if concept.project_id
            else template_image_url(t_cat, t_slug)
        )
        computed_preview = concept.preview_spec or _build_preview_spec(
            category,
            preset,
            nav_links,
            client_text=client_text,
            extraction=extraction,
            intelligence=suite.intelligence,
        )
        updated.append(
            concept.model_copy(
                update={
                    "template_key": t_key,
                    "image_status": "generated",
                    "image_url": img_url,
                    "thumbnail_url": f"{img_url}?variant=thumb",
                    "image_mime_type": "image/svg+xml",
                    "image_source": "curated_template",
                    "is_curated_template": True,
                    "ai_image_state": (
                        "queued" if concept.ai_image_state == "idle" else concept.ai_image_state
                    ),
                    "design_category": concept.design_category or computed_preview["websiteType"],
                    "layout_architecture": concept.layout_architecture or preset.layout_architecture,
                    "visual_style_summary": concept.visual_style_summary or preset.visual_style,
                    "why_it_suits": concept.why_it_suits or f"{preset.suitability_hook}",
                    "relevance_rank": concept.relevance_rank or (idx + offset + 1),
                    "relevance_score": concept.relevance_score or max(70, 95 - (idx * 5)),
                    "preview_spec": computed_preview,
                }
            )
        )
    return suite.model_copy(update={"concepts": updated})


def _render_card_row(
    cards: tuple[tuple[str, str, str], ...],
    start_x: int,
    start_y: int,
    card_w: int,
    card_h: int,
    gap: int,
    *,
    card_bg: str,
    card_border: str,
    surface: str,
    primary: str,
    accent: str,
    ink: str,
    muted: str,
) -> str:
    blocks = []
    for i, (title, sub, badge) in enumerate(cards[:3]):
        cx = start_x + i * (card_w + gap)
        blocks.append(
            f'<rect x="{cx}" y="{start_y}" width="{card_w}" height="{card_h}" rx="14" fill="{card_bg}" stroke="{card_border}" stroke-width="1.5" />'
            f'<rect x="{cx + 16}" y="{start_y + 16}" width="{card_w - 32}" height="{int(card_h * 0.4)}" rx="10" fill="{surface}" />'
            f'<circle cx="{cx + 42}" cy="{start_y + 48}" r="14" fill="{accent}" opacity="0.24" />'
            f'<circle cx="{cx + 42}" cy="{start_y + 48}" r="6" fill="{accent}" />'
            f'<rect x="{cx + 68}" y="{start_y + 38}" width="{int(card_w * 0.46)}" height="10" rx="5" fill="{primary}" opacity="0.3" />'
            f'<rect x="{cx + 68}" y="{start_y + 56}" width="{int(card_w * 0.34)}" height="8" rx="4" fill="{muted}" opacity="0.4" />'
            f'<rect x="{cx + 16}" y="{start_y + int(card_h * 0.48)}" width="88" height="22" rx="11" fill="{surface}" stroke="{card_border}" />'
            f'<text x="{cx + 60}" y="{start_y + int(card_h * 0.48) + 15}" text-anchor="middle" font-family="Inter, sans-serif" font-size="10" font-weight="700" fill="{accent}">{escape(badge[:14])}</text>'
            f'<text x="{cx + 16}" y="{start_y + int(card_h * 0.74)}" font-family="Georgia, serif" font-size="16" font-weight="700" fill="{ink}">{escape(title[:24])}</text>'
            f'<text x="{cx + 16}" y="{start_y + int(card_h * 0.88)}" font-family="Inter, sans-serif" font-size="11.5" fill="{muted}">{escape(sub[:34])}</text>'
        )
    return "".join(blocks)


def _safe_svg_font(font_name: str, *, fallback_serif: bool = False) -> str:
    clean = re.sub(r"[^A-Za-z0-9 \-]", "", (font_name or "")).strip()
    if fallback_serif:
        return f"'{clean}', Georgia, serif" if clean else "Georgia, serif"
    return f"'{clean}', Inter, sans-serif" if clean else "Inter, sans-serif"


def _render_svg_scene(
    *,
    arch: str,
    brand_name: str,
    website_type: str,
    domain_hint: str,
    hero_headline: str,
    hero_subcopy: str,
    primary_cta: str,
    secondary_cta: str,
    nav_links: tuple[str, ...],
    cards: tuple[tuple[str, str, str], ...],
    heading_font: str,
    body_font: str,
    visual_style: str,
    primary: str,
    surface: str,
    accent: str,
    bg: str,
    ink: str,
) -> bytes:
    """Render any of 15 crisp vector UI studio architectures from dynamic project data."""
    is_dark = arch == "immersive_dark" or bg.lower().startswith("#0") or bg.lower().startswith("#11")
    chrome_bg = "#171C26" if is_dark else "#EAE4DC"
    card_bg = "#161B26" if is_dark else "#FFFFFF"
    card_border = "#2A3244" if is_dark else "#E5DDD3"
    muted = "#9CA3AF" if is_dark else "#5C534E"
    btn_text = "#0B0F17" if is_dark else "#FFFFFF"
    btn_bg = accent if is_dark else primary

    serif_like = any(
        tok in heading_font.lower()
        for tok in ("playfair", "serif", "fraunces", "cormorant", "newsreader", "garamond")
    )
    h_font = _safe_svg_font(heading_font, fallback_serif=serif_like)
    b_font = _safe_svg_font(body_font, fallback_serif=False)

    hl_lines = textwrap.wrap(hero_headline or website_type, width=28)[:2]
    hl_1 = hl_lines[0] if hl_lines else website_type
    hl_2 = hl_lines[1] if len(hl_lines) > 1 else ""
    sub_lines = textwrap.wrap(hero_subcopy or "", width=54)[:2]
    sub_1 = sub_lines[0] if sub_lines else ""
    sub_2 = sub_lines[1] if len(sub_lines) > 1 else ""

    safe_nav = tuple((list(nav_links) + ["Overview", "Features", "Explore", "Contact"])[:4])
    c0, c1, c2 = (list(cards) + [("Core Feature", "Client capability", "Core")] * 3)[:3]

    # Standalone Non-Browser Frames (Mobile Apps & Brand Moodboards)
    if arch == "mobile_app_frames":
        phones_svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="800" viewBox="0 0 1200 800" fill="none">
  <defs>
    <linearGradient id="mobHeroGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{primary}" />
      <stop offset="100%" stop-color="{accent}" />
    </linearGradient>
    <filter id="mobShadow" x="-10%" y="-10%" width="125%" height="125%">
      <feDropShadow dx="0" dy="14" stdDeviation="16" flood-color="#0F172A" flood-opacity="0.14" />
    </filter>
  </defs>
  <rect width="1200" height="800" fill="{surface}" />
  <circle cx="220" cy="140" r="190" fill="{primary}" opacity="0.06" />
  <circle cx="990" cy="650" r="220" fill="{accent}" opacity="0.08" />

  <!-- Top Studio Caption Strip -->
  <text x="80" y="64" font-family="{b_font}" font-size="12" font-weight="700" fill="{accent}" letter-spacing="1.4">{escape(website_type.upper())}</text>
  <text x="80" y="96" font-family="{h_font}" font-size="26" font-weight="700" fill="{ink}">{escape(brand_name)} — Interactive Mobile UI Flow</text>
  <rect x="880" y="62" width="240" height="32" rx="16" fill="{card_bg}" stroke="{card_border}" />
  <text x="1000" y="83" text-anchor="middle" font-family="{b_font}" font-size="11.5" font-weight="600" fill="{primary}">iOS &amp; Android Responsive</text>

  <!-- Phone 1: Onboarding & Entry -->
  <g filter="url(#mobShadow)">
    <rect x="92" y="148" width="296" height="588" rx="38" fill="{ink}" />
    <rect x="102" y="158" width="276" height="568" rx="30" fill="{bg}" />
  </g>
  <rect x="200" y="170" width="80" height="14" rx="7" fill="{ink}" opacity="0.88" />
  <text x="128" y="218" font-family="{b_font}" font-size="10.5" font-weight="700" fill="{accent}">01 · WELCOME</text>
  <rect x="128" y="236" width="224" height="164" rx="22" fill="url(#mobHeroGrad)" />
  <circle cx="240" cy="306" r="38" fill="#FFFFFF" opacity="0.2" />
  <circle cx="240" cy="306" r="18" fill="#FFFFFF" opacity="0.9" />
  <text x="240" y="368" text-anchor="middle" font-family="{b_font}" font-size="12" font-weight="700" fill="#FFFFFF">{escape(brand_name[:22])}</text>
  <text x="128" y="440" font-family="{h_font}" font-size="20" font-weight="700" fill="{ink}">{escape(hl_1[:22])}</text>
  <text x="128" y="468" font-family="{h_font}" font-size="20" font-weight="700" fill="{ink}">{escape((hl_2 or c0[0])[:22])}</text>
  <text x="128" y="502" font-family="{b_font}" font-size="12" fill="{muted}">{escape(sub_1[:36])}</text>
  <rect x="128" y="538" width="224" height="54" rx="14" fill="{surface}" stroke="{card_border}" />
  <text x="144" y="562" font-family="{b_font}" font-size="12" font-weight="700" fill="{ink}">{escape(c0[0][:24])}</text>
  <text x="144" y="580" font-family="{b_font}" font-size="10.5" fill="{muted}">{escape(c0[1][:30])}</text>
  <rect x="128" y="636" width="224" height="46" rx="23" fill="{primary}" />
  <text x="240" y="664" text-anchor="middle" font-family="{b_font}" font-size="13" font-weight="700" fill="#FFFFFF">{escape(primary_cta[:20])}</text>

  <!-- Phone 2 (Elevated Center): Main Active Hub -->
  <g filter="url(#mobShadow)">
    <rect x="444" y="124" width="312" height="624" rx="40" fill="{ink}" />
    <rect x="454" y="134" width="292" height="604" rx="32" fill="{bg}" />
  </g>
  <rect x="556" y="146" width="88" height="14" rx="7" fill="{ink}" opacity="0.9" />
  <text x="478" y="196" font-family="{h_font}" font-size="18" font-weight="700" fill="{ink}">{escape(safe_nav[0])}</text>
  <circle cx="712" cy="190" r="14" fill="{surface}" stroke="{card_border}" />
  <rect x="478" y="216" width="244" height="36" rx="18" fill="{surface}" stroke="{card_border}" />
  <text x="498" y="238" font-family="{b_font}" font-size="11.5" fill="{muted}">Search {escape(website_type.lower()[:22])}...</text>

  <rect x="478" y="268" width="244" height="122" rx="18" fill="{primary}" />
  <text x="496" y="298" font-family="{b_font}" font-size="10" font-weight="700" fill="#FFFFFF" opacity="0.82">FEATURED MODULE</text>
  <text x="496" y="328" font-family="{h_font}" font-size="18" font-weight="700" fill="#FFFFFF">{escape(c0[0][:21])}</text>
  <text x="496" y="352" font-family="{b_font}" font-size="11.5" fill="#FFFFFF" opacity="0.88">{escape(c0[1][:30])}</text>
  <rect x="496" y="362" width="76" height="18" rx="9" fill="{accent}" />
  <text x="534" y="375" text-anchor="middle" font-family="{b_font}" font-size="9.5" font-weight="700" fill="#FFFFFF">{escape(c0[2][:10])}</text>

  <rect x="478" y="406" width="244" height="92" rx="16" fill="{card_bg}" stroke="{card_border}" />
  <text x="498" y="438" font-family="{b_font}" font-size="14" font-weight="700" fill="{ink}">{escape(c1[0][:22])}</text>
  <text x="498" y="460" font-family="{b_font}" font-size="11.5" fill="{muted}">{escape(c1[1][:32])}</text>
  <rect x="498" y="472" width="66" height="16" rx="8" fill="{surface}" />
  <text x="531" y="484" text-anchor="middle" font-family="{b_font}" font-size="9.5" font-weight="700" fill="{primary}">{escape(c1[2][:10])}</text>

  <rect x="478" y="512" width="244" height="92" rx="16" fill="{card_bg}" stroke="{card_border}" />
  <text x="498" y="544" font-family="{b_font}" font-size="14" font-weight="700" fill="{ink}">{escape(c2[0][:22])}</text>
  <text x="498" y="566" font-family="{b_font}" font-size="11.5" fill="{muted}">{escape(c2[1][:32])}</text>
  <rect x="498" y="578" width="66" height="16" rx="8" fill="{surface}" />
  <text x="531" y="590" text-anchor="middle" font-family="{b_font}" font-size="9.5" font-weight="700" fill="{accent}">{escape(c2[2][:10])}</text>

  <!-- Bottom Mobile Tab Bar -->
  <rect x="454" y="666" width="292" height="72" rx="20" fill="{card_bg}" stroke="{card_border}" />
  <circle cx="504" cy="692" r="8" fill="{primary}" />
  <text x="504" y="718" text-anchor="middle" font-family="{b_font}" font-size="9.5" font-weight="700" fill="{primary}">{escape(safe_nav[0][:9])}</text>
  <circle cx="568" cy="692" r="7" fill="{muted}" opacity="0.35" />
  <text x="568" y="718" text-anchor="middle" font-family="{b_font}" font-size="9.5" fill="{muted}">{escape(safe_nav[1][:9])}</text>
  <circle cx="632" cy="692" r="7" fill="{muted}" opacity="0.35" />
  <text x="632" y="718" text-anchor="middle" font-family="{b_font}" font-size="9.5" fill="{muted}">{escape(safe_nav[2][:9])}</text>
  <circle cx="696" cy="692" r="7" fill="{muted}" opacity="0.35" />
  <text x="696" y="718" text-anchor="middle" font-family="{b_font}" font-size="9.5" fill="{muted}">{escape(safe_nav[3][:9])}</text>

  <!-- Phone 3: Action & Detail View -->
  <g filter="url(#mobShadow)">
    <rect x="812" y="148" width="296" height="588" rx="38" fill="{ink}" />
    <rect x="822" y="158" width="276" height="568" rx="30" fill="{bg}" />
  </g>
  <rect x="920" y="170" width="80" height="14" rx="7" fill="{ink}" opacity="0.88" />
  <text x="846" y="218" font-family="{b_font}" font-size="10.5" font-weight="700" fill="{accent}">03 · {escape(safe_nav[1].upper()[:16])}</text>
  <rect x="846" y="236" width="228" height="118" rx="18" fill="{surface}" stroke="{card_border}" />
  <text x="866" y="274" font-family="{h_font}" font-size="17" font-weight="700" fill="{ink}">{escape(c1[0][:21])}</text>
  <text x="866" y="298" font-family="{b_font}" font-size="11.5" fill="{muted}">{escape(c1[1][:30])}</text>
  <rect x="866" y="314" width="90" height="22" rx="11" fill="{accent}" />
  <text x="911" y="329" text-anchor="middle" font-family="{b_font}" font-size="10" font-weight="700" fill="#FFFFFF">Active Flow</text>

  <rect x="846" y="374" width="228" height="52" rx="12" fill="{card_bg}" stroke="{card_border}" />
  <text x="864" y="405" font-family="{b_font}" font-size="12" font-weight="600" fill="{ink}">1 · {escape(safe_nav[0][:22])}</text>
  <rect x="846" y="438" width="228" height="52" rx="12" fill="{card_bg}" stroke="{card_border}" />
  <text x="864" y="469" font-family="{b_font}" font-size="12" font-weight="600" fill="{ink}">2 · {escape(safe_nav[2][:22])}</text>
  <rect x="846" y="502" width="228" height="52" rx="12" fill="{card_bg}" stroke="{card_border}" />
  <text x="864" y="533" font-family="{b_font}" font-size="12" font-weight="600" fill="{ink}">3 · {escape(safe_nav[3][:22])}</text>

  <rect x="846" y="636" width="228" height="46" rx="23" fill="{accent}" />
  <text x="960" y="664" text-anchor="middle" font-family="{b_font}" font-size="13" font-weight="700" fill="#FFFFFF">{escape(secondary_cta[:20])}</text>
</svg>"""
        return phones_svg.encode("utf-8")

    if arch == "brand_moodboard":
        mood_svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="800" viewBox="0 0 1200 800" fill="none">
  <rect width="1200" height="800" fill="{surface}" />
  <rect x="40" y="36" width="1120" height="728" rx="24" fill="{bg}" stroke="{card_border}" stroke-width="2" />

  <!-- Moodboard Studio Header -->
  <text x="84" y="88" font-family="{b_font}" font-size="11.5" font-weight="700" fill="{accent}" letter-spacing="1.6">VISUAL DIRECTION MOODBOARD</text>
  <text x="84" y="124" font-family="{h_font}" font-size="30" font-weight="700" fill="{ink}">{escape(brand_name)} — {escape(website_type[:34])}</text>
  <rect x="876" y="76" width="240" height="36" rx="18" fill="{surface}" stroke="{card_border}" />
  <text x="996" y="99" text-anchor="middle" font-family="{b_font}" font-size="12" font-weight="600" fill="{primary}">{escape(domain_hint)}</text>
  <line x1="84" y1="148" x2="1116" y2="148" stroke="{card_border}" stroke-width="1" />

  <!-- Top Left: Expressive Typography Specimen -->
  <rect x="84" y="172" width="490" height="310" rx="20" fill="{surface}" stroke="{card_border}" />
  <text x="114" y="212" font-family="{b_font}" font-size="11" font-weight="700" fill="{accent}">TYPOGRAPHY SYSTEM</text>
  <text x="114" y="316" font-family="{h_font}" font-size="94" font-weight="700" fill="{primary}">Aa Bb</text>
  <text x="114" y="366" font-family="{h_font}" font-size="22" font-weight="700" fill="{ink}">{escape(hl_1[:34])}</text>
  <text x="114" y="396" font-family="{b_font}" font-size="13.5" fill="{muted}">{escape(sub_1[:46])}</text>
  <rect x="114" y="422" width="206" height="36" rx="10" fill="{bg}" stroke="{card_border}" />
  <text x="130" y="445" font-family="{b_font}" font-size="12" font-weight="700" fill="{ink}">Display: {escape(heading_font[:18])}</text>
  <rect x="334" y="422" width="206" height="36" rx="10" fill="{bg}" stroke="{card_border}" />
  <text x="350" y="445" font-family="{b_font}" font-size="12" font-weight="600" fill="{ink}">UI Body: {escape(body_font[:18])}</text>

  <!-- Top Right: 5-Tile Brand Color Palette -->
  <rect x="598" y="172" width="518" height="310" rx="20" fill="{card_bg}" stroke="{card_border}" />
  <text x="628" y="212" font-family="{b_font}" font-size="11" font-weight="700" fill="{accent}">COLOUR TOKENS</text>

  <rect x="628" y="232" width="84" height="178" rx="14" fill="{primary}" />
  <text x="670" y="434" text-anchor="middle" font-family="{b_font}" font-size="11" font-weight="700" fill="{ink}">{escape(primary)}</text>
  <text x="670" y="452" text-anchor="middle" font-family="{b_font}" font-size="10" fill="{muted}">Primary</text>

  <rect x="722" y="232" width="84" height="178" rx="14" fill="{accent}" />
  <text x="764" y="434" text-anchor="middle" font-family="{b_font}" font-size="11" font-weight="700" fill="{ink}">{escape(accent)}</text>
  <text x="764" y="452" text-anchor="middle" font-family="{b_font}" font-size="10" fill="{muted}">Accent</text>

  <rect x="816" y="232" width="84" height="178" rx="14" fill="{surface}" stroke="{card_border}" />
  <text x="858" y="434" text-anchor="middle" font-family="{b_font}" font-size="11" font-weight="700" fill="{ink}">{escape(surface)}</text>
  <text x="858" y="452" text-anchor="middle" font-family="{b_font}" font-size="10" fill="{muted}">Surface</text>

  <rect x="910" y="232" width="84" height="178" rx="14" fill="{bg}" stroke="{card_border}" />
  <text x="952" y="434" text-anchor="middle" font-family="{b_font}" font-size="11" font-weight="700" fill="{ink}">{escape(bg)}</text>
  <text x="952" y="452" text-anchor="middle" font-family="{b_font}" font-size="10" fill="{muted}">Canvas</text>

  <rect x="1004" y="232" width="84" height="178" rx="14" fill="{ink}" />
  <text x="1046" y="434" text-anchor="middle" font-family="{b_font}" font-size="11" font-weight="700" fill="{ink}">{escape(ink)}</text>
  <text x="1046" y="452" text-anchor="middle" font-family="{b_font}" font-size="10" fill="{muted}">Ink</text>

  <!-- Bottom Row: UI Component Kit & Navigation Blueprint -->
  <rect x="84" y="504" width="490" height="222" rx="20" fill="{card_bg}" stroke="{card_border}" />
  <text x="114" y="542" font-family="{b_font}" font-size="11" font-weight="700" fill="{accent}">UI COMPONENT TOKENS</text>
  <rect x="114" y="564" width="176" height="44" rx="22" fill="{primary}" />
  <text x="202" y="591" text-anchor="middle" font-family="{b_font}" font-size="13" font-weight="700" fill="#FFFFFF">{escape(primary_cta[:18])}</text>
  <rect x="306" y="564" width="164" height="44" rx="22" fill="{surface}" stroke="{card_border}" />
  <text x="388" y="591" text-anchor="middle" font-family="{b_font}" font-size="13" font-weight="600" fill="{ink}">{escape(secondary_cta[:18])}</text>
  <rect x="114" y="628" width="430" height="72" rx="14" fill="{surface}" stroke="{card_border}" />
  <text x="136" y="658" font-family="{h_font}" font-size="16" font-weight="700" fill="{ink}">{escape(c0[0][:28])}</text>
  <text x="136" y="680" font-family="{b_font}" font-size="12" fill="{muted}">{escape(c0[1][:44])}</text>

  <rect x="598" y="504" width="518" height="222" rx="20" fill="{primary}" />
  <text x="630" y="544" font-family="{b_font}" font-size="11" font-weight="700" fill="#FFFFFF" opacity="0.82">INFORMATION ARCHITECTURE</text>
  <text x="630" y="576" font-family="{h_font}" font-size="22" font-weight="700" fill="#FFFFFF">{escape(visual_style[:38])}</text>
  <rect x="630" y="604" width="212" height="44" rx="12" fill="#FFFFFF" opacity="0.14" />
  <text x="650" y="631" font-family="{b_font}" font-size="13" font-weight="600" fill="#FFFFFF">01 · {escape(safe_nav[0])}</text>
  <rect x="860" y="604" width="224" height="44" rx="12" fill="#FFFFFF" opacity="0.14" />
  <text x="880" y="631" font-family="{b_font}" font-size="13" font-weight="600" fill="#FFFFFF">02 · {escape(safe_nav[1])}</text>
  <rect x="630" y="662" width="212" height="44" rx="12" fill="#FFFFFF" opacity="0.14" />
  <text x="650" y="689" font-family="{b_font}" font-size="13" font-weight="600" fill="#FFFFFF">03 · {escape(safe_nav[2])}</text>
  <rect x="860" y="662" width="224" height="44" rx="12" fill="{accent}" />
  <text x="880" y="689" font-family="{b_font}" font-size="13" font-weight="700" fill="#FFFFFF">04 · {escape(safe_nav[3])}</text>
</svg>"""
        return mood_svg.encode("utf-8")

    nav_svg = "".join(
        f'<text x="{430 + i * 112}" y="106" font-family="{b_font}" font-size="13.5" font-weight="500" fill="{muted}">{escape(link[:16])}</text>'
        for i, link in enumerate(safe_nav)
    )
    body_svg = ""

    if arch == "analytics_dashboard":
        side_items = "".join(
            f'<rect x="112" y="{176 + i * 44}" width="176" height="34" rx="10" fill="{accent if i == 0 else "transparent"}" />'
            f'<text x="132" y="{198 + i * 44}" font-family="{b_font}" font-size="12.5" font-weight="600" fill="#FFFFFF" opacity="{1.0 if i == 0 else 0.72}">{escape(link[:18])}</text>'
            for i, link in enumerate(safe_nav)
        )
        body_svg = f"""
        <!-- Left App Sidebar + Top Bar + KPI Metrics + Spline Trend Chart -->
        <rect x="96" y="146" width="208" height="524" rx="18" fill="{primary}" />
        {side_items}
        <rect x="112" y="592" width="176" height="56" rx="12" fill="#FFFFFF" opacity="0.12" />
        <text x="130" y="616" font-family="{b_font}" font-size="10.5" font-weight="700" fill="#FFFFFF" opacity="0.8">STATUS</text>
        <text x="130" y="636" font-family="{b_font}" font-size="12.5" font-weight="700" fill="#FFFFFF">All Systems Live</text>

        <!-- Search + Summary Strip -->
        <rect x="326" y="146" width="778" height="54" rx="14" fill="{card_bg}" stroke="{card_border}" />
        <text x="348" y="178" font-family="{h_font}" font-size="16" font-weight="700" fill="{ink}">{escape(website_type[:34])}</text>
        <rect x="780" y="157" width="180" height="32" rx="16" fill="{surface}" stroke="{card_border}" />
        <text x="870" y="177" text-anchor="middle" font-family="{b_font}" font-size="11.5" fill="{muted}">Last 30 Days</text>
        <rect x="974" y="157" width="114" height="32" rx="16" fill="{btn_bg}" />
        <text x="1031" y="177" text-anchor="middle" font-family="{b_font}" font-size="11.5" font-weight="700" fill="{btn_text}">{escape(primary_cta[:14])}</text>

        <!-- 3 KPI Metric Cards -->
        <rect x="326" y="216" width="246" height="104" rx="14" fill="{card_bg}" stroke="{card_border}" />
        <text x="346" y="246" font-family="{b_font}" font-size="11" font-weight="700" fill="{muted}">01 · {escape(c0[0][:20].upper())}</text>
        <text x="346" y="286" font-family="{h_font}" font-size="24" font-weight="700" fill="{ink}">+24.8%</text>
        <rect x="488" y="270" width="66" height="22" rx="11" fill="{surface}" />
        <text x="521" y="285" text-anchor="middle" font-family="{b_font}" font-size="10" font-weight="700" fill="{accent}">{escape(c0[2][:9])}</text>

        <rect x="592" y="216" width="246" height="104" rx="14" fill="{card_bg}" stroke="{card_border}" />
        <text x="612" y="246" font-family="{b_font}" font-size="11" font-weight="700" fill="{muted}">02 · {escape(c1[0][:20].upper())}</text>
        <text x="612" y="286" font-family="{h_font}" font-size="24" font-weight="700" fill="{ink}">99.4%</text>
        <rect x="754" y="270" width="66" height="22" rx="11" fill="{surface}" />
        <text x="787" y="285" text-anchor="middle" font-family="{b_font}" font-size="10" font-weight="700" fill="{primary}">Active</text>

        <rect x="858" y="216" width="246" height="104" rx="14" fill="{card_bg}" stroke="{card_border}" />
        <text x="878" y="246" font-family="{b_font}" font-size="11" font-weight="700" fill="{muted}">03 · {escape(c2[0][:20].upper())}</text>
        <text x="878" y="286" font-family="{h_font}" font-size="24" font-weight="700" fill="{ink}">1,420</text>
        <rect x="1020" y="270" width="66" height="22" rx="11" fill="{surface}" />
        <text x="1053" y="285" text-anchor="middle" font-family="{b_font}" font-size="10" font-weight="700" fill="{accent}">Tracked</text>

        <!-- Main Chart Card + Side Breakdown Card -->
        <rect x="326" y="336" width="500" height="222" rx="16" fill="{card_bg}" stroke="{card_border}" />
        <text x="350" y="368" font-family="{h_font}" font-size="15" font-weight="700" fill="{ink}">Performance Overview · {escape(c0[0][:20])}</text>
        <line x1="350" y1="410" x2="800" y2="410" stroke="{card_border}" stroke-dasharray="4 4" />
        <line x1="350" y1="460" x2="800" y2="460" stroke="{card_border}" stroke-dasharray="4 4" />
        <line x1="350" y1="510" x2="800" y2="510" stroke="{card_border}" />
        <path d="M 354 504 C 414 486, 454 434, 514 442 C 574 450, 624 396, 684 404 C 734 410, 764 380, 798 372" stroke="{accent}" stroke-width="3.5" fill="none" stroke-linecap="round" />
        <circle cx="514" cy="442" r="5" fill="{accent}" />
        <circle cx="684" cy="404" r="5" fill="{accent}" />
        <circle cx="798" cy="372" r="6" fill="{primary}" />

        <rect x="844" y="336" width="260" height="222" rx="16" fill="{card_bg}" stroke="{card_border}" />
        <text x="866" y="368" font-family="{h_font}" font-size="15" font-weight="700" fill="{ink}">Module Breakdown</text>
        <text x="866" y="406" font-family="{b_font}" font-size="11.5" font-weight="600" fill="{ink}">{escape(c0[0][:24])}</text>
        <rect x="866" y="416" width="214" height="10" rx="5" fill="{surface}" />
        <rect x="866" y="416" width="166" height="10" rx="5" fill="{primary}" />
        <text x="866" y="454" font-family="{b_font}" font-size="11.5" font-weight="600" fill="{ink}">{escape(c1[0][:24])}</text>
        <rect x="866" y="464" width="214" height="10" rx="5" fill="{surface}" />
        <rect x="866" y="464" width="134" height="10" rx="5" fill="{accent}" />
        <text x="866" y="502" font-family="{b_font}" font-size="11.5" font-weight="600" fill="{ink}">{escape(c2[0][:24])}</text>
        <rect x="866" y="512" width="214" height="10" rx="5" fill="{surface}" />
        <rect x="866" y="512" width="184" height="10" rx="5" fill="{primary}" opacity="0.7" />

        <!-- Bottom Activity Records Strip -->
        <rect x="326" y="574" width="778" height="96" rx="14" fill="{card_bg}" stroke="{card_border}" />
        <text x="350" y="604" font-family="{b_font}" font-size="11" font-weight="700" fill="{muted}">RECENT WORKSPACE ITEMS</text>
        <text x="350" y="632" font-family="{b_font}" font-size="13" font-weight="600" fill="{ink}">{escape(c0[0][:26])} — {escape(c0[1][:34])}</text>
        <text x="350" y="654" font-family="{b_font}" font-size="12.5" fill="{muted}">{escape(c1[0][:26])} · {escape(c2[0][:26])}</text>
        """
    elif arch == "catalog_filter_grid":
        body_svg = f"""
        <!-- Top Search & Sort Control Bar -->
        <rect x="96" y="148" width="1008" height="54" rx="14" fill="{surface}" stroke="{card_border}" />
        <rect x="114" y="159" width="440" height="32" rx="16" fill="{card_bg}" stroke="{card_border}" />
        <text x="134" y="179" font-family="{b_font}" font-size="12" fill="{muted}">Search {escape(website_type.lower()[:32])}...</text>
        <rect x="816" y="159" width="144" height="32" rx="16" fill="{card_bg}" stroke="{card_border}" />
        <text x="888" y="179" text-anchor="middle" font-family="{b_font}" font-size="11.5" font-weight="600" fill="{ink}">Sort: Featured</text>
        <rect x="972" y="159" width="114" height="32" rx="16" fill="{btn_bg}" />
        <text x="1029" y="179" text-anchor="middle" font-family="{b_font}" font-size="11.5" font-weight="700" fill="{btn_text}">Filter (4)</text>

        <!-- Left Faceted Filter Rail -->
        <rect x="96" y="218" width="236" height="452" rx="16" fill="{card_bg}" stroke="{card_border}" />
        <text x="120" y="252" font-family="{h_font}" font-size="16" font-weight="700" fill="{ink}">Filters</text>
        <rect x="120" y="274" width="18" height="18" rx="5" fill="{accent}" />
        <text x="148" y="288" font-family="{b_font}" font-size="12.5" font-weight="600" fill="{ink}">{escape(safe_nav[0][:18])}</text>
        <rect x="120" y="308" width="18" height="18" rx="5" fill="{surface}" stroke="{card_border}" />
        <text x="148" y="322" font-family="{b_font}" font-size="12.5" fill="{muted}">{escape(safe_nav[1][:18])}</text>
        <rect x="120" y="342" width="18" height="18" rx="5" fill="{surface}" stroke="{card_border}" />
        <text x="148" y="356" font-family="{b_font}" font-size="12.5" fill="{muted}">{escape(safe_nav[2][:18])}</text>
        <rect x="120" y="376" width="18" height="18" rx="5" fill="{surface}" stroke="{card_border}" />
        <text x="148" y="390" font-family="{b_font}" font-size="12.5" fill="{muted}">{escape(safe_nav[3][:18])}</text>
        <line x1="120" y1="416" x2="308" y2="416" stroke="{card_border}" />
        <text x="120" y="444" font-family="{b_font}" font-size="11.5" font-weight="700" fill="{muted}">RANGE / TIER</text>
        <rect x="120" y="460" width="188" height="8" rx="4" fill="{surface}" />
        <rect x="120" y="460" width="124" height="8" rx="4" fill="{primary}" />
        <circle cx="244" cy="464" r="8" fill="{accent}" />

        <!-- Right 2x2 Responsive Catalog Item Grid -->
        <rect x="354" y="218" width="364" height="216" rx="16" fill="{card_bg}" stroke="{card_border}" />
        <rect x="372" y="234" width="328" height="88" rx="12" fill="{surface}" />
        <rect x="386" y="248" width="76" height="20" rx="10" fill="{accent}" />
        <text x="424" y="262" text-anchor="middle" font-family="{b_font}" font-size="9.5" font-weight="700" fill="#FFFFFF">{escape(c0[2][:10])}</text>
        <text x="372" y="352" font-family="{h_font}" font-size="17" font-weight="700" fill="{ink}">{escape(c0[0][:24])}</text>
        <text x="372" y="376" font-family="{b_font}" font-size="12" fill="{muted}">{escape(c0[1][:34])}</text>
        <rect x="580" y="390" width="120" height="30" rx="15" fill="{btn_bg}" />
        <text x="640" y="409" text-anchor="middle" font-family="{b_font}" font-size="11" font-weight="700" fill="{btn_text}">Select Item</text>

        <rect x="740" y="218" width="364" height="216" rx="16" fill="{card_bg}" stroke="{card_border}" />
        <rect x="758" y="234" width="328" height="88" rx="12" fill="{surface}" />
        <rect x="772" y="248" width="76" height="20" rx="10" fill="{primary}" />
        <text x="810" y="262" text-anchor="middle" font-family="{b_font}" font-size="9.5" font-weight="700" fill="#FFFFFF">{escape(c1[2][:10])}</text>
        <text x="758" y="352" font-family="{h_font}" font-size="17" font-weight="700" fill="{ink}">{escape(c1[0][:24])}</text>
        <text x="758" y="376" font-family="{b_font}" font-size="12" fill="{muted}">{escape(c1[1][:34])}</text>
        <rect x="966" y="390" width="120" height="30" rx="15" fill="{surface}" stroke="{card_border}" />
        <text x="1026" y="409" text-anchor="middle" font-family="{b_font}" font-size="11" font-weight="600" fill="{ink}">Quick View</text>

        <rect x="354" y="454" width="364" height="216" rx="16" fill="{card_bg}" stroke="{card_border}" />
        <rect x="372" y="470" width="328" height="88" rx="12" fill="{surface}" />
        <text x="372" y="588" font-family="{h_font}" font-size="17" font-weight="700" fill="{ink}">{escape(c2[0][:24])}</text>
        <text x="372" y="612" font-family="{b_font}" font-size="12" fill="{muted}">{escape(c2[1][:34])}</text>

        <rect x="740" y="454" width="364" height="216" rx="16" fill="{card_bg}" stroke="{card_border}" />
        <rect x="758" y="470" width="328" height="88" rx="12" fill="{primary}" opacity="0.12" />
        <text x="758" y="588" font-family="{h_font}" font-size="17" font-weight="700" fill="{ink}">Featured Curated Collection</text>
        <text x="758" y="612" font-family="{b_font}" font-size="12" fill="{muted}">Includes {escape(', '.join(safe_nav[:2]))}</text>
        """
    elif arch == "product_detail":
        body_svg = f"""
        <!-- Split Product/Offering Detail Page: Gallery Left + Specs & Option Picker Right -->
        <text x="96" y="168" font-family="{b_font}" font-size="12" fill="{muted}">Home / {escape(safe_nav[0])} / {escape(c0[0][:24])}</text>
        <rect x="96" y="186" width="510" height="356" rx="20" fill="{surface}" stroke="{card_border}" />
        <circle cx="351" cy="350" r="88" fill="{primary}" opacity="0.14" />
        <circle cx="351" cy="350" r="44" fill="{accent}" opacity="0.28" />
        <text x="351" y="356" text-anchor="middle" font-family="{h_font}" font-size="22" font-weight="700" fill="{primary}">{escape(c0[0][:22])}</text>

        <!-- Gallery Thumbnails -->
        <rect x="96" y="562" width="156" height="106" rx="14" fill="{card_bg}" stroke="{primary}" stroke-width="2" />
        <rect x="273" y="562" width="156" height="106" rx="14" fill="{surface}" stroke="{card_border}" />
        <rect x="450" y="562" width="156" height="106" rx="14" fill="{surface}" stroke="{card_border}" />

        <!-- Right Conversion & Spec Rail -->
        <rect x="646" y="186" width="126" height="26" rx="13" fill="{surface}" stroke="{card_border}" />
        <text x="709" y="203" text-anchor="middle" font-family="{b_font}" font-size="10.5" font-weight="700" fill="{accent}">{escape(c0[2][:12])}</text>
        <text x="646" y="252" font-family="{h_font}" font-size="31" font-weight="700" fill="{ink}">{escape(hl_1[:28])}</text>
        <text x="646" y="288" font-family="{h_font}" font-size="24" font-weight="700" fill="{ink}">{escape(c0[0][:28])}</text>
        <text x="646" y="324" font-family="{b_font}" font-size="13.5" fill="{muted}">{escape(sub_1[:46])}</text>

        <text x="646" y="370" font-family="{b_font}" font-size="11.5" font-weight="700" fill="{muted}">SELECT OPTION / CONFIGURATION</text>
        <rect x="646" y="384" width="138" height="38" rx="12" fill="{primary}" />
        <text x="715" y="408" text-anchor="middle" font-family="{b_font}" font-size="11.5" font-weight="700" fill="#FFFFFF">{escape(c0[0][:14])}</text>
        <rect x="796" y="384" width="144" height="38" rx="12" fill="{surface}" stroke="{card_border}" />
        <text x="868" y="408" text-anchor="middle" font-family="{b_font}" font-size="11.5" font-weight="600" fill="{ink}">{escape(c1[0][:14])}</text>
        <rect x="952" y="384" width="144" height="38" rx="12" fill="{surface}" stroke="{card_border}" />
        <text x="1024" y="408" text-anchor="middle" font-family="{b_font}" font-size="11.5" font-weight="600" fill="{ink}">{escape(c2[0][:14])}</text>

        <rect x="646" y="446" width="450" height="114" rx="14" fill="{card_bg}" stroke="{card_border}" />
        <text x="668" y="476" font-family="{b_font}" font-size="12" font-weight="700" fill="{ink}">Included Highlights</text>
        <text x="668" y="502" font-family="{b_font}" font-size="12" fill="{muted}">• {escape(c1[0][:28])} — {escape(c1[1][:26])}</text>
        <text x="668" y="528" font-family="{b_font}" font-size="12" fill="{muted}">• {escape(c2[0][:28])} — {escape(c2[1][:26])}</text>

        <rect x="646" y="586" width="290" height="50" rx="25" fill="{btn_bg}" />
        <text x="791" y="616" text-anchor="middle" font-family="{b_font}" font-size="14" font-weight="700" fill="{btn_text}">{escape(primary_cta)}</text>
        <rect x="950" y="586" width="146" height="50" rx="25" fill="{surface}" stroke="{card_border}" />
        <text x="1023" y="616" text-anchor="middle" font-family="{b_font}" font-size="13" font-weight="600" fill="{ink}">{escape(secondary_cta[:14])}</text>
        """
    elif arch == "minimal_clean":
        body_svg = f"""
        <rect x="470" y="158" width="260" height="26" rx="13" fill="{surface}" stroke="{card_border}" />
        <text x="600" y="175" text-anchor="middle" font-family="{b_font}" font-size="11" font-weight="600" fill="{primary}">{escape(website_type.upper()[:28])}</text>
        <text x="600" y="232" text-anchor="middle" font-family="{h_font}" font-size="38" font-weight="700" fill="{ink}">{escape(hero_headline[:40])}</text>
        <text x="600" y="270" text-anchor="middle" font-family="{b_font}" font-size="15" fill="{muted}">{escape(sub_1)}</text>
        <rect x="424" y="298" width="168" height="42" rx="21" fill="{btn_bg}" />
        <text x="508" y="324" text-anchor="middle" font-family="{b_font}" font-size="13.5" font-weight="600" fill="{btn_text}">{escape(primary_cta[:18])}</text>
        <rect x="608" y="298" width="168" height="42" rx="21" fill="{card_bg}" stroke="{card_border}" />
        <text x="692" y="324" text-anchor="middle" font-family="{b_font}" font-size="13.5" font-weight="600" fill="{ink}">{escape(secondary_cta[:18])}</text>
        <line x1="96" y1="366" x2="1104" y2="366" stroke="{card_border}" stroke-width="1" />
        {_render_card_row((c0, c1, c2), 96, 392, 322, 268, 21, card_bg=card_bg, card_border=card_border, surface=surface, primary=primary, accent=accent, ink=ink, muted=muted)}
        """
    elif arch == "bento_mosaic":
        body_svg = f"""
        <rect x="96" y="152" width="540" height="330" rx="18" fill="{surface}" stroke="{card_border}" stroke-width="1.5" />
        <rect x="128" y="182" width="170" height="24" rx="12" fill="{card_bg}" stroke="{card_border}" />
        <text x="213" y="198" text-anchor="middle" font-family="{b_font}" font-size="10.5" font-weight="700" fill="{primary}">{escape(brand_name.upper()[:20])}</text>
        <text x="128" y="246" font-family="{h_font}" font-size="30" font-weight="700" fill="{ink}">{escape(hl_1)}</text>
        <text x="128" y="284" font-family="{h_font}" font-size="30" font-weight="700" fill="{ink}">{escape(hl_2)}</text>
        <text x="128" y="324" font-family="{b_font}" font-size="13.5" fill="{muted}">{escape(sub_1[:50])}</text>
        <rect x="128" y="362" width="174" height="44" rx="22" fill="{primary}" />
        <text x="215" y="389" text-anchor="middle" font-family="{b_font}" font-size="13.5" font-weight="600" fill="#FFFFFF">{escape(primary_cta[:18])}</text>
        <rect x="316" y="362" width="154" height="44" rx="22" fill="{card_bg}" stroke="{card_border}" />
        <text x="393" y="389" text-anchor="middle" font-family="{b_font}" font-size="13" font-weight="600" fill="{ink}">{escape(secondary_cta[:18])}</text>

        <rect x="654" y="152" width="450" height="156" rx="18" fill="{card_bg}" stroke="{card_border}" stroke-width="1.5" />
        <rect x="678" y="176" width="110" height="22" rx="11" fill="{surface}" />
        <text x="733" y="191" text-anchor="middle" font-family="{b_font}" font-size="10.5" font-weight="700" fill="{accent}">{escape(c0[2][:12])}</text>
        <text x="678" y="226" font-family="{h_font}" font-size="20" font-weight="700" fill="{ink}">{escape(c0[0][:24])}</text>
        <text x="678" y="250" font-family="{b_font}" font-size="13" fill="{muted}">{escape(c0[1][:34])}</text>

        <rect x="654" y="326" width="216" height="156" rx="18" fill="{primary}" />
        <text x="676" y="364" font-family="{b_font}" font-size="11" font-weight="600" fill="#FFFFFF" opacity="0.8">{escape(c1[2][:12])}</text>
        <text x="676" y="398" font-family="{h_font}" font-size="18" font-weight="700" fill="#FFFFFF">{escape(c1[0][:18])}</text>
        <text x="676" y="424" font-family="{b_font}" font-size="12" fill="#FFFFFF" opacity="0.85">{escape(c1[1][:24])}</text>

        <rect x="888" y="326" width="216" height="156" rx="18" fill="{card_bg}" stroke="{card_border}" stroke-width="1.5" />
        <text x="910" y="364" font-family="{b_font}" font-size="11" font-weight="700" fill="{accent}">{escape(c2[2][:12])}</text>
        <text x="910" y="398" font-family="{h_font}" font-size="18" font-weight="700" fill="{ink}">{escape(c2[0][:18])}</text>
        <text x="910" y="424" font-family="{b_font}" font-size="12" fill="{muted}">{escape(c2[1][:24])}</text>

        <rect x="96" y="502" width="1008" height="164" rx="18" fill="{card_bg}" stroke="{card_border}" />
        <text x="128" y="542" font-family="{b_font}" font-size="12" font-weight="700" fill="{primary}">KEY USER JOURNEYS</text>
        <rect x="128" y="564" width="290" height="72" rx="12" fill="{surface}" />
        <text x="148" y="596" font-family="{b_font}" font-size="14" font-weight="700" fill="{ink}">01 · {escape(safe_nav[0])}</text>
        <text x="148" y="616" font-family="{b_font}" font-size="12" fill="{muted}">Interactive visual showcase</text>
        <rect x="448" y="564" width="290" height="72" rx="12" fill="{surface}" />
        <text x="468" y="596" font-family="{b_font}" font-size="14" font-weight="700" fill="{ink}">02 · {escape(safe_nav[1])}</text>
        <text x="468" y="616" font-family="{b_font}" font-size="12" fill="{muted}">Clear actions &amp; specifications</text>
        <rect x="768" y="564" width="304" height="72" rx="12" fill="{surface}" />
        <text x="788" y="596" font-family="{b_font}" font-size="14" font-weight="700" fill="{ink}">03 · {escape(safe_nav[-1])}</text>
        <text x="788" y="616" font-family="{b_font}" font-size="12" fill="{muted}">Direct inquiry &amp; conversion</text>
        """
    elif arch == "asymmetric_bold":
        body_svg = f"""
        <rect x="96" y="148" width="1008" height="206" rx="20" fill="{primary}" />
        <rect x="132" y="176" width="190" height="24" rx="12" fill="{accent}" />
        <text x="227" y="192" text-anchor="middle" font-family="{b_font}" font-size="10.5" font-weight="700" fill="#FFFFFF">{escape(website_type.upper()[:24])}</text>
        <text x="132" y="242" font-family="{h_font}" font-size="33" font-weight="800" fill="#FFFFFF">{escape(hero_headline[:44])}</text>
        <text x="132" y="276" font-family="{b_font}" font-size="14.5" fill="#FFFFFF" opacity="0.86">{escape(sub_1)}</text>
        <rect x="132" y="294" width="176" height="40" rx="20" fill="#FFFFFF" />
        <text x="220" y="319" text-anchor="middle" font-family="{b_font}" font-size="13.5" font-weight="700" fill="{primary}">{escape(primary_cta[:18])}</text>
        <rect x="860" y="182" width="210" height="140" rx="16" fill="{card_bg}" opacity="0.16" />
        <text x="965" y="244" text-anchor="middle" font-family="{h_font}" font-size="22" font-weight="800" fill="#FFFFFF">{escape(c0[2][:12])}</text>
        <text x="965" y="272" text-anchor="middle" font-family="{b_font}" font-size="12" fill="#FFFFFF" opacity="0.85">{escape(c0[0][:18])}</text>

        <rect x="96" y="376" width="580" height="292" rx="18" fill="{card_bg}" stroke="{card_border}" stroke-width="1.5" />
        <rect x="122" y="402" width="528" height="150" rx="12" fill="{surface}" />
        <text x="144" y="468" font-family="{h_font}" font-size="23" font-weight="700" fill="{ink}">{escape(c1[0][:28])}</text>
        <text x="144" y="496" font-family="{b_font}" font-size="14" fill="{muted}">{escape(c1[1][:42])}</text>
        <text x="122" y="592" font-family="{b_font}" font-size="16" font-weight="700" fill="{ink}">Featured Capabilities &amp; Client Proof</text>
        <text x="122" y="618" font-family="{b_font}" font-size="13" fill="{muted}">Tailored sections: {escape(', '.join(safe_nav))}</text>

        <rect x="698" y="376" width="406" height="136" rx="18" fill="{accent}" />
        <text x="726" y="422" font-family="{h_font}" font-size="18" font-weight="800" fill="#FFFFFF">{escape(c2[0][:24])}</text>
        <text x="726" y="450" font-family="{b_font}" font-size="13" fill="#FFFFFF" opacity="0.92">{escape(c2[1][:34])}</text>
        <text x="726" y="484" font-family="{b_font}" font-size="12.5" font-weight="700" fill="#FFFFFF">{escape(secondary_cta[:18])} -></text>

        <rect x="698" y="532" width="406" height="136" rx="18" fill="{surface}" stroke="{card_border}" />
        <text x="726" y="578" font-family="{h_font}" font-size="18" font-weight="700" fill="{ink}">Responsive Across Devices</text>
        <text x="726" y="606" font-family="{b_font}" font-size="12.5" fill="{muted}">Structured visual contrast built for conversion.</text>
        """
    elif arch == "immersive_dark":
        body_svg = f"""
        <ellipse cx="600" cy="285" rx="340" ry="150" fill="{accent}" opacity="0.11" />
        <rect x="440" y="152" width="320" height="24" rx="12" fill="{surface}" stroke="{card_border}" />
        <text x="600" y="168" text-anchor="middle" font-family="{b_font}" font-size="10.5" font-weight="600" fill="{accent}">{escape(website_type.upper()[:28])}</text>
        <text x="600" y="216" text-anchor="middle" font-family="{h_font}" font-size="35" font-weight="700" fill="{ink}">{escape(hero_headline[:42])}</text>
        <text x="600" y="248" text-anchor="middle" font-family="{b_font}" font-size="14" fill="{muted}">{escape(sub_1)}</text>
        <rect x="430" y="270" width="166" height="40" rx="20" fill="{accent}" />
        <text x="513" y="295" text-anchor="middle" font-family="{b_font}" font-size="13.5" font-weight="700" fill="#0B0F17">{escape(primary_cta[:18])}</text>
        <rect x="610" y="270" width="160" height="40" rx="20" fill="{surface}" stroke="{card_border}" />
        <text x="690" y="295" text-anchor="middle" font-family="{b_font}" font-size="13.5" font-weight="600" fill="{ink}">{escape(secondary_cta[:18])}</text>

        <rect x="150" y="334" width="900" height="332" rx="18" fill="{surface}" stroke="{card_border}" stroke-width="1.5" />
        {_render_card_row((c0, c1, c2), 178, 366, 266, 268, 22, card_bg="#0F1420", card_border=card_border, surface="#1E293B", primary=accent, accent=accent, ink="#F8FAFC", muted="#94A3B8")}
        """
    elif arch == "sidebar_rail":
        rail_nav = "".join(
            f'<rect x="114" y="{176 + i * 44}" width="164" height="34" rx="10" fill="{btn_bg if i == 0 else "transparent"}" />'
            f'<text x="132" y="{198 + i * 44}" font-family="{b_font}" font-size="13" font-weight="600" fill="{"#FFFFFF" if i == 0 else muted}">{escape(link[:18])}</text>'
            for i, link in enumerate(safe_nav)
        )
        body_svg = f"""
        <rect x="96" y="148" width="200" height="520" rx="16" fill="{surface}" stroke="{card_border}" />
        {rail_nav}
        <rect x="318" y="148" width="786" height="170" rx="16" fill="{card_bg}" stroke="{card_border}" />
        <text x="346" y="192" font-family="{h_font}" font-size="27" font-weight="700" fill="{ink}">{escape(hero_headline[:42])}</text>
        <text x="346" y="222" font-family="{b_font}" font-size="13.5" fill="{muted}">{escape(sub_1)}</text>
        <rect x="346" y="246" width="168" height="40" rx="20" fill="{btn_bg}" />
        <text x="430" y="271" text-anchor="middle" font-family="{b_font}" font-size="13" font-weight="600" fill="#FFFFFF">{escape(primary_cta[:18])}</text>
        {_render_card_row((c0, c1, c2), 318, 340, 248, 326, 20, card_bg=card_bg, card_border=card_border, surface=surface, primary=primary, accent=accent, ink=ink, muted=muted)}
        """
    elif arch == "magazine_masthead":
        body_svg = f"""
        <text x="600" y="168" text-anchor="middle" font-family="{h_font}" font-size="26" font-weight="700" fill="{ink}">{escape(website_type.upper()[:34])}</text>
        <line x1="96" y1="184" x2="1104" y2="184" stroke="{ink}" stroke-width="2" />
        <rect x="96" y="204" width="590" height="462" rx="16" fill="{card_bg}" stroke="{card_border}" />
        <rect x="118" y="226" width="546" height="222" rx="12" fill="{surface}" />
        <text x="142" y="346" font-family="{h_font}" font-size="24" font-weight="700" fill="{primary}">{escape(c0[0][:28])}</text>
        <text x="118" y="486" font-family="{h_font}" font-size="26" font-weight="700" fill="{ink}">{escape(hl_1)}</text>
        <text x="118" y="520" font-family="{h_font}" font-size="26" font-weight="700" fill="{ink}">{escape(hl_2)}</text>
        <text x="118" y="556" font-family="{b_font}" font-size="13.5" fill="{muted}">{escape(sub_1)}</text>
        <rect x="118" y="592" width="166" height="42" rx="21" fill="{btn_bg}" />
        <text x="201" y="618" text-anchor="middle" font-family="{b_font}" font-size="13" font-weight="600" fill="#FFFFFF">{escape(primary_cta[:18])}</text>

        <rect x="708" y="204" width="396" height="142" rx="14" fill="{card_bg}" stroke="{card_border}" />
        <text x="732" y="242" font-family="{b_font}" font-size="11" font-weight="700" fill="{accent}">01 · {escape(c0[2][:12])}</text>
        <text x="732" y="274" font-family="{h_font}" font-size="18" font-weight="700" fill="{ink}">{escape(c0[0][:24])}</text>
        <text x="732" y="302" font-family="{b_font}" font-size="12.5" fill="{muted}">{escape(c0[1][:34])}</text>

        <rect x="708" y="364" width="396" height="142" rx="14" fill="{card_bg}" stroke="{card_border}" />
        <text x="732" y="402" font-family="{b_font}" font-size="11" font-weight="700" fill="{accent}">02 · {escape(c1[2][:12])}</text>
        <text x="732" y="434" font-family="{h_font}" font-size="18" font-weight="700" fill="{ink}">{escape(c1[0][:24])}</text>
        <text x="732" y="462" font-family="{b_font}" font-size="12.5" fill="{muted}">{escape(c1[1][:34])}</text>

        <rect x="708" y="524" width="396" height="142" rx="14" fill="{surface}" stroke="{card_border}" />
        <text x="732" y="562" font-family="{b_font}" font-size="11" font-weight="700" fill="{primary}">03 · {escape(c2[2][:12])}</text>
        <text x="732" y="594" font-family="{h_font}" font-size="18" font-weight="700" fill="{ink}">{escape(c2[0][:24])}</text>
        <text x="732" y="622" font-family="{b_font}" font-size="12.5" fill="{muted}">{escape(c2[1][:34])}</text>
        """
    elif arch == "action_widget":
        body_svg = f"""
        <text x="96" y="216" font-family="{h_font}" font-size="33" font-weight="700" fill="{ink}">{escape(hl_1)}</text>
        <text x="96" y="254" font-family="{h_font}" font-size="33" font-weight="700" fill="{ink}">{escape(hl_2)}</text>
        <text x="96" y="294" font-family="{b_font}" font-size="14" fill="{muted}">{escape(sub_1)}</text>
        <text x="96" y="316" font-family="{b_font}" font-size="14" fill="{muted}">{escape(sub_2)}</text>
        <rect x="96" y="348" width="160" height="40" rx="20" fill="{surface}" stroke="{card_border}" />
        <text x="176" y="373" text-anchor="middle" font-family="{b_font}" font-size="13" font-weight="600" fill="{primary}">{escape(secondary_cta[:18])}</text>

        <rect x="636" y="154" width="468" height="270" rx="18" fill="{card_bg}" stroke="{primary}" stroke-width="2" />
        <text x="666" y="194" font-family="{b_font}" font-size="16" font-weight="700" fill="{ink}">Quick {escape(primary_cta[:18])}</text>
        <rect x="666" y="212" width="408" height="40" rx="10" fill="{surface}" stroke="{card_border}" />
        <text x="682" y="237" font-family="{b_font}" font-size="12.5" fill="{muted}">Select option: {escape(c0[0][:26])}</text>
        <rect x="666" y="264" width="196" height="40" rx="10" fill="{surface}" stroke="{card_border}" />
        <text x="682" y="289" font-family="{b_font}" font-size="12.5" fill="{muted}">Preferred slot / option</text>
        <rect x="878" y="264" width="196" height="40" rx="10" fill="{surface}" stroke="{card_border}" />
        <text x="894" y="289" font-family="{b_font}" font-size="12.5" fill="{muted}">Contact details</text>
        <rect x="666" y="324" width="408" height="46" rx="23" fill="{btn_bg}" />
        <text x="870" y="352" text-anchor="middle" font-family="{b_font}" font-size="14" font-weight="700" fill="#FFFFFF">{escape(primary_cta[:20])}</text>
        <text x="870" y="398" text-anchor="middle" font-family="{b_font}" font-size="11" fill="{muted}">Instant confirmation · Zero obligation</text>

        {_render_card_row((c0, c1, c2), 96, 448, 322, 220, 21, card_bg=card_bg, card_border=card_border, surface=surface, primary=primary, accent=accent, ink=ink, muted=muted)}
        """
    elif arch == "panorama_gallery":
        body_svg = f"""
        <rect x="96" y="156" width="170" height="270" rx="16" fill="{surface}" opacity="0.7" />
        <rect x="286" y="148" width="628" height="286" rx="20" fill="{primary}" />
        <text x="600" y="220" text-anchor="middle" font-family="{b_font}" font-size="11" font-weight="600" fill="#FFFFFF" opacity="0.8">{escape(website_type.upper()[:28])}</text>
        <text x="600" y="274" text-anchor="middle" font-family="{h_font}" font-size="31" font-weight="700" fill="#FFFFFF">{escape(hero_headline[:38])}</text>
        <text x="600" y="310" text-anchor="middle" font-family="{b_font}" font-size="14" fill="#FFFFFF" opacity="0.86">{escape(sub_1)}</text>
        <rect x="506" y="342" width="188" height="42" rx="21" fill="{accent}" />
        <text x="600" y="368" text-anchor="middle" font-family="{b_font}" font-size="13.5" font-weight="700" fill="#FFFFFF">{escape(primary_cta[:18])}</text>
        <rect x="934" y="156" width="170" height="270" rx="16" fill="{surface}" opacity="0.7" />
        {_render_card_row((c0, c1, c2), 96, 456, 322, 212, 21, card_bg=card_bg, card_border=card_border, surface=surface, primary=primary, accent=accent, ink=ink, muted=muted)}
        """
    elif arch == "monogram_tiers":
        body_svg = f"""
        <text x="600" y="198" text-anchor="middle" font-family="{h_font}" font-size="33" font-weight="700" fill="{ink}">{escape(hero_headline[:42])}</text>
        <text x="600" y="232" text-anchor="middle" font-family="{b_font}" font-size="14" fill="{muted}">{escape(sub_1)}</text>
        <rect x="96" y="272" width="322" height="386" rx="16" fill="{card_bg}" stroke="{card_border}" stroke-width="1.5" />
        <text x="128" y="320" font-family="{b_font}" font-size="12" font-weight="700" fill="{accent}">{escape(c0[2][:14])}</text>
        <text x="128" y="356" font-family="{h_font}" font-size="22" font-weight="700" fill="{ink}">{escape(c0[0][:20])}</text>
        <text x="128" y="388" font-family="{b_font}" font-size="13" fill="{muted}">{escape(c0[1][:30])}</text>
        <rect x="128" y="576" width="258" height="42" rx="21" fill="{surface}" stroke="{card_border}" />
        <text x="257" y="602" text-anchor="middle" font-family="{b_font}" font-size="13" font-weight="600" fill="{ink}">{escape(secondary_cta[:18])}</text>

        <rect x="439" y="256" width="322" height="402" rx="18" fill="{primary}" />
        <rect x="469" y="284" width="116" height="24" rx="12" fill="{accent}" />
        <text x="527" y="300" text-anchor="middle" font-family="{b_font}" font-size="10.5" font-weight="700" fill="#FFFFFF">RECOMMENDED</text>
        <text x="469" y="346" font-family="{h_font}" font-size="24" font-weight="700" fill="#FFFFFF">{escape(c1[0][:20])}</text>
        <text x="469" y="378" font-family="{b_font}" font-size="13.5" fill="#FFFFFF" opacity="0.86">{escape(c1[1][:30])}</text>
        <text x="469" y="424" font-family="{b_font}" font-size="22" font-weight="800" fill="#FFFFFF">{escape(c1[2][:14])}</text>
        <rect x="469" y="576" width="262" height="44" rx="22" fill="#FFFFFF" />
        <text x="600" y="603" text-anchor="middle" font-family="{b_font}" font-size="13.5" font-weight="700" fill="{primary}">{escape(primary_cta[:18])}</text>

        <rect x="782" y="272" width="322" height="386" rx="16" fill="{card_bg}" stroke="{card_border}" stroke-width="1.5" />
        <text x="814" y="320" font-family="{b_font}" font-size="12" font-weight="700" fill="{accent}">{escape(c2[2][:14])}</text>
        <text x="814" y="356" font-family="{h_font}" font-size="22" font-weight="700" fill="{ink}">{escape(c2[0][:20])}</text>
        <text x="814" y="388" font-family="{b_font}" font-size="13" fill="{muted}">{escape(c2[1][:30])}</text>
        <rect x="814" y="576" width="258" height="42" rx="21" fill="{surface}" stroke="{card_border}" />
        <text x="943" y="602" text-anchor="middle" font-family="{b_font}" font-size="13" font-weight="600" fill="{ink}">{escape(secondary_cta[:18])}</text>
        """
    else:
        # Default: split_editorial
        body_svg = f"""
        <rect x="96" y="160" width="220" height="26" rx="13" fill="{surface}" stroke="{card_border}" />
        <text x="206" y="177" text-anchor="middle" font-family="{b_font}" font-size="10.5" font-weight="700" fill="{accent}">{escape(website_type.upper()[:24])}</text>
        <text x="96" y="226" font-family="{h_font}" font-size="33" font-weight="700" fill="{ink}">{escape(hl_1)}</text>
        <text x="96" y="266" font-family="{h_font}" font-size="33" font-weight="700" fill="{ink}">{escape(hl_2)}</text>
        <text x="96" y="304" font-family="{b_font}" font-size="14" fill="{muted}">{escape(sub_1)}</text>
        <text x="96" y="324" font-family="{b_font}" font-size="14" fill="{muted}">{escape(sub_2)}</text>
        <rect x="96" y="354" width="170" height="42" rx="21" fill="{btn_bg}" />
        <text x="181" y="380" text-anchor="middle" font-family="{b_font}" font-size="13.5" font-weight="600" fill="{btn_text}">{escape(primary_cta[:18])}</text>
        <rect x="280" y="354" width="146" height="42" rx="21" fill="{card_bg}" stroke="{card_border}" />
        <text x="353" y="380" text-anchor="middle" font-family="{b_font}" font-size="13" font-weight="600" fill="{ink}">{escape(secondary_cta[:18])}</text>

        <rect x="646" y="152" width="458" height="262" rx="18" fill="{card_bg}" stroke="{card_border}" stroke-width="1.5" />
        <rect x="670" y="176" width="410" height="128" rx="12" fill="{surface}" />
        <circle cx="712" cy="240" r="24" fill="{primary}" opacity="0.16" />
        <circle cx="712" cy="240" r="11" fill="{accent}" />
        <text x="754" y="224" font-family="{h_font}" font-size="16" font-weight="700" fill="{ink}">{escape(c0[0][:24])}</text>
        <text x="754" y="246" font-family="{b_font}" font-size="11.5" fill="{muted}">{escape(c0[1][:30])}</text>
        <rect x="754" y="262" width="114" height="26" rx="13" fill="{btn_bg}" />
        <text x="811" y="279" text-anchor="middle" font-family="{b_font}" font-size="11" font-weight="600" fill="{btn_text}">{escape(c0[2][:12])}</text>
        <rect x="670" y="320" width="196" height="72" rx="10" fill="{bg}" stroke="{card_border}" />
        <text x="688" y="348" font-family="{b_font}" font-size="13" font-weight="700" fill="{ink}">{escape(c1[0][:20])}</text>
        <text x="688" y="370" font-family="{b_font}" font-size="11" fill="{muted}">{escape(c1[1][:26])}</text>
        <rect x="884" y="320" width="196" height="72" rx="10" fill="{bg}" stroke="{card_border}" />
        <text x="902" y="348" font-family="{b_font}" font-size="13" font-weight="700" fill="{ink}">{escape(c2[0][:20])}</text>
        <text x="902" y="370" font-family="{b_font}" font-size="11" fill="{muted}">{escape(c2[1][:26])}</text>

        {_render_card_row((c0, c1, c2), 96, 446, 322, 220, 21, card_bg=card_bg, card_border=card_border, surface=surface, primary=primary, accent=accent, ink=ink, muted=muted)}
        """

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="800" viewBox="0 0 1200 800" fill="none">
  <rect width="1200" height="800" fill="{chrome_bg}" />
  <rect x="44" y="28" width="1112" height="744" rx="20" fill="{bg}" stroke="{card_border}" stroke-width="2" />
  <path d="M 44 48 C 44 37 53 28 64 28 L 1136 28 C 1147 28 1156 37 1156 48 L 1156 72 L 44 72 Z" fill="{chrome_bg}" />
  <circle cx="74" cy="50" r="6" fill="#E11D48" opacity="0.65" />
  <circle cx="94" cy="50" r="6" fill="#F59E0B" opacity="0.7" />
  <circle cx="114" cy="50" r="6" fill="#10B981" opacity="0.7" />
  <rect x="390" y="37" width="420" height="26" rx="13" fill="{card_bg}" stroke="{card_border}" />
  <text x="600" y="54" text-anchor="middle" font-family="{b_font}" font-size="12" fill="{muted}">https://{escape(domain_hint)}</text>

  <rect x="96" y="88" width="28" height="28" rx="8" fill="{btn_bg}" />
  <text x="134" y="108" font-family="{h_font}" font-size="18" font-weight="700" fill="{ink}">{escape(brand_name[:22])}</text>
  {nav_svg}
  <rect x="960" y="86" width="144" height="34" rx="17" fill="{btn_bg}" />
  <text x="1032" y="107" text-anchor="middle" font-family="{b_font}" font-size="12" font-weight="600" fill="{btn_text}">{escape(primary_cta[:18])}</text>
  <line x1="96" y1="132" x2="1104" y2="132" stroke="{card_border}" stroke-width="1" />

  {body_svg}

  <rect x="96" y="692" width="1008" height="52" rx="12" fill="{surface}" stroke="{card_border}" />
  <text x="120" y="723" font-family="{b_font}" font-size="12" font-weight="600" fill="{ink}">{escape(heading_font)} + {escape(body_font)} · {escape(visual_style[:44])}</text>
  <circle cx="840" cy="718" r="9" fill="{primary}" />
  <circle cx="864" cy="718" r="9" fill="{surface}" stroke="{card_border}" />
  <circle cx="888" cy="718" r="9" fill="{accent}" />
  <text x="912" y="722" font-family="{b_font}" font-size="12" fill="{muted}">{escape(primary)} · {escape(accent)}</text>
</svg>"""
    return svg.encode("utf-8")


@lru_cache(maxsize=256)
def render_template_svg(category_key: str, variant_slug: str) -> bytes:
    """Render distinct curated category SVG UI mockups cleanly (cached in RAM)."""
    category = _CATEGORIES.get(category_key, _CATEGORIES["business"])
    preset = _preset_by_slug(variant_slug)
    return _render_svg_scene(
        arch=preset.layout_architecture,
        brand_name=preset.name,
        website_type=category.website_type,
        domain_hint=category.domain_hint,
        hero_headline=category.hero_headline,
        hero_subcopy=category.hero_subcopy,
        primary_cta=category.primary_cta,
        secondary_cta=category.secondary_cta,
        nav_links=category.nav_links,
        cards=category.cards,
        heading_font=preset.heading_font,
        body_font=preset.body_font,
        visual_style=preset.visual_style,
        primary=preset.primary_hex,
        surface=preset.secondary_hex,
        accent=preset.accent_hex,
        bg=preset.background_hex,
        ink=preset.text_hex,
    )


def render_concept_svg(
    concept: DesignConcept | dict[str, Any],
    *,
    intelligence: WebsiteDesignIntelligence | dict[str, Any] | None = None,
    category_key: str = "business",
    variant_slug: str = "luxury-editorial",
) -> bytes:
    """Render an SVG studio preview driven directly by the concept's own project data and edits."""
    c_dict = concept.model_dump() if isinstance(concept, DesignConcept) else dict(concept or {})
    intel_dict = (
        intelligence.model_dump()
        if isinstance(intelligence, WebsiteDesignIntelligence)
        else (dict(intelligence) if isinstance(intelligence, dict) else {})
    )
    t_cat, t_slug = parse_template_key(str(c_dict.get("template_key") or f"{category_key}/{variant_slug}"))
    category = _CATEGORIES.get(t_cat, _CATEGORIES["business"])
    preset = preset_for_role(str(c_dict.get("layout_architecture") or ""), 0) if c_dict.get("layout_architecture") else _preset_by_slug(t_slug)

    spec = c_dict.get("preview_spec") or {}
    pal = c_dict.get("color_palette") or {}
    typo = c_dict.get("typography") or {}

    raw_cards = spec.get("cards") or []
    parsed_cards: list[tuple[str, str, str]] = []
    for item in raw_cards[:3]:
        if isinstance(item, dict):
            parsed_cards.append(
                (
                    str(item.get("title") or "Feature"),
                    str(item.get("subtitle") or "Project capability"),
                    str(item.get("badge") or "Core"),
                )
            )
    while len(parsed_cards) < 3:
        parsed_cards.append(category.cards[len(parsed_cards)])

    nav_links = tuple(str(x) for x in (spec.get("navLinks") or category.nav_links)[:4])
    raw_type = str(
        spec.get("websiteType")
        or c_dict.get("design_category")
        or intel_dict.get("website_type")
        or category.website_type
    ).strip()
    website_type = (
        raw_type.replace("_", " ").title()
        if "_" in raw_type or raw_type == raw_type.lower()
        else raw_type
    )
    raw_name = str(c_dict.get("name") or preset.name).strip()
    brand_name = (
        raw_name.replace("_", " ").title()
        if "_" in raw_name or raw_name == raw_name.lower()
        else raw_name
    )
    hero_headline = str(
        spec.get("heroHeadline")
        or intel_dict.get("primary_purpose")
        or category.hero_headline
    )
    hero_subcopy = str(
        spec.get("heroSubcopy")
        or c_dict.get("why_it_suits")
        or category.hero_subcopy
    )
    return _render_svg_scene(
        arch=str(c_dict.get("layout_architecture") or spec.get("layoutArchitecture") or preset.layout_architecture),
        brand_name=brand_name,
        website_type=website_type,
        domain_hint=str(spec.get("domainHint") or category.domain_hint),
        hero_headline=hero_headline,
        hero_subcopy=hero_subcopy,
        primary_cta=str(spec.get("primaryCta") or category.primary_cta),
        secondary_cta=str(spec.get("secondaryCta") or category.secondary_cta),
        nav_links=nav_links,
        cards=(parsed_cards[0], parsed_cards[1], parsed_cards[2]),
        heading_font=str(typo.get("heading_font") or preset.heading_font),
        body_font=str(typo.get("body_font") or preset.body_font),
        visual_style=str(c_dict.get("visual_style_summary") or preset.visual_style),
        primary=str(pal.get("primary_hex") or preset.primary_hex),
        surface=str(pal.get("secondary_hex") or preset.secondary_hex),
        accent=str(pal.get("accent_hex") or preset.accent_hex),
        bg=str(pal.get("background_hex") or preset.background_hex),
        ink=str(pal.get("text_hex") or preset.text_hex),
    )
