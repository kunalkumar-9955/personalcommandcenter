from typing import Dict, Any, List


COMPATIBLE = "CLOUDFLARE FREE COMPATIBLE"
CHANGES = "COMPATIBLE WITH CHANGES"
NOT_COMPATIBLE = "NOT COMPATIBLE WITH CLOUDFLARE FREE"
PAID_REQUIRED = "PAID SERVICE REQUIRED"
NEEDS_CONFIGURATION = "NEEDS CONFIGURATION"


def classify_cloudflare_free(project, architecture: Dict[str, Any], cloudflare_account=None) -> Dict[str, Any]:
    framework = str(architecture.get("framework") or "").lower()
    database = str(
        (architecture.get("database_details") or {}).get("engine")
        or architecture.get("database")
        or ""
    ).lower()
    env_inventory = architecture.get("env_inventory") or []
    missing_env = []
    for item in env_inventory:
        if isinstance(item, dict):
            name = item.get("name")
            required = item.get("required", True)
            if name and required and not item.get("configured", False):
                missing_env.append(name)

    base = {
        "project_id": str(project.id),
        "project_name": project.friendly_name,
        "provider": "cloudflare",
        "policy": "free_only",
        "frontend": architecture.get("frontend_details", {}).get("framework") or framework,
        "backend": architecture.get("backend_details", {}).get("framework")
            or (framework if framework not in {"react", "vue", "svelte", "vite", "static_html", "nextjs", "nuxt"} else "Not documented"),
        "database": database or "None",
        "estimated_resources": "Unknown until account API and build verification are available",
        "reason": "",
        "required_changes": [],
        "alternative_provider": None,
        "alternative_tier": "Unknown",
        "paid_feature": None,
        "missing_configuration": sorted(set(missing_env)),
        "status": COMPATIBLE,
    }

    if missing_env:
        base.update({
            "status": NEEDS_CONFIGURATION,
            "reason": "Required environment variable configuration is missing.",
            "missing_configuration": sorted(set(missing_env)),
        })
        return base

    static_frontends = {"react", "vue", "svelte", "vite", "static_html", "astro", "gatsby"}
    workers_backends = {"express", "hono", "workers", "fastify", "node"}

    if framework in static_frontends:
        if not cloudflare_account:
            base.update({
                "status": NEEDS_CONFIGURATION,
                "reason": "The project is Cloudflare Free compatible, but no active Cloudflare account is connected.",
                "missing_configuration": ["CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID"],
            })
            return base
        base["reason"] = "Static frontend is compatible with Cloudflare Pages/Workers Assets on Free."
        base["estimated_resources"] = "Static build and site hosting; exact quota verification required"
        return base

    if framework in {"nuxt"}:
        base.update({
            "status": CHANGES,
            "reason": "Nuxt requires a verified Cloudflare-compatible output and adapter.",
            "required_changes": ["Configure Nuxt for Cloudflare Pages or Workers output", "Verify server routes and runtime APIs"],
            "alternative_provider": "Vercel",
            "alternative_tier": "Free tier with limits",
        })
        return base

    if framework in {"nextjs"}:
        base.update({
            "status": CHANGES,
            "reason": "Next.js may require Cloudflare OpenNext adaptation and verification of unsupported runtime features.",
            "required_changes": ["Use the Cloudflare-compatible Next.js adapter", "Verify server routes, rendering mode and runtime APIs"],
            "alternative_provider": "Vercel",
            "alternative_tier": "Free tier with limits",
        })
        return base

    if framework in workers_backends:
        if not cloudflare_account:
            base.update({
                "status": NEEDS_CONFIGURATION,
                "reason": "The Worker backend is potentially compatible, but no active Cloudflare account is connected.",
                "missing_configuration": ["CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID"],
            })
            return base
        base["reason"] = "A Workers-compatible backend is potentially eligible, subject to runtime and request limit verification."
        base["estimated_resources"] = "Worker CPU/requests/limits require account-plan verification"
        return base

    if framework in {"django", "flask", "fastapi", "python_generic"}:
        if database and any(name in database for name in ("postgres", "mysql", "mongo")):
            base.update({
                "status": PAID_REQUIRED,
                "reason": "This Python application needs a persistent backend/database setup; the required external database may not be available within the requested free-only policy.",
                "paid_feature": "External managed database or paid compute may be required",
                "alternative_provider": "Render",
                "alternative_tier": "Free tier may have limits or may require payment",
            })
        else:
            base.update({
                "status": NOT_COMPATIBLE,
                "reason": "Native Python application runtimes are not equivalent to Cloudflare Workers/PAGES free server runtimes.",
                "required_changes": ["Port the backend to a supported Workers runtime or use a compatible service"],
                "alternative_provider": "Render",
                "alternative_tier": "Free tier with limits",
            })
        return base

    if framework in {"java", "spring", "kotlin", "go", "rust", "php", "ruby", "rails", "dotnet"}:
        base.update({
            "status": NOT_COMPATIBLE,
            "reason": f"{framework.title()} runtime is not directly suitable for the Cloudflare Free Pages/Workers-only deployment policy.",
            "alternative_provider": "Render",
            "alternative_tier": "Free tier with limits",
        })
        return base

    base.update({
        "status": NEEDS_CONFIGURATION,
        "reason": "The framework/runtime could not be verified as Cloudflare Free compatible.",
        "required_changes": ["Provide framework and build configuration", "Verify account and runtime compatibility"],
    })
    return base
