"""Written product profiles for the larger comparison (#165).

Each profile has the one-sentence description sent to the model, the category of request it
serves, capability terms, what the product is NOT (limits) and competitor names. The decision
model receives `description` and `limits`; the dictionary rules use all fields.
Descriptions are written from public product pages, not by the products' owners.
"""
PROFILES = {
    "Obsidian": {
        "category": "notes",
        "description": "A local-first note-taking and personal knowledge base app that stores plain Markdown files "
                       "on your device, with backlinks, a graph view and community plugins, on desktop and mobile.",
        "limits": "It is not a team wiki or real-time collaborative document editor, not a task or project manager, "
                  "not a database or spreadsheet tool and not a web app in a browser. It is closed source and "
                  "syncing between devices is a paid add-on.",
        "capability": ["note", "notes", "note-taking", "notetaking", "markdown", "knowledge base", "second brain",
                       "zettelkasten", "pkm", "backlink", "personal wiki", "journal"],
        "competitors": ["notion", "evernote", "logseq", "joplin", "onenote", "roam", "bear", "apple notes",
                        "standard notes", "anytype", "simplenote", "typora", "trilium"],
        "limit_terms": ["collaborat", "real-time", "team wiki", "teams", "kanban", "project management",
                        "spreadsheet", "database", "open source only", "open-source only", "fully open source",
                        "browser-based", "web-based", "self-hosted web"],
    },
    "Bitwarden": {
        "category": "passwords",
        "description": "An open-source password manager that stores logins, passkeys and authenticator codes in an "
                       "encrypted vault with browser extensions and mobile and desktop apps, as a hosted service or "
                       "self-hosted.",
        "limits": "It is not an enterprise privileged-access or infrastructure secrets platform, not a two-factor "
                  "authenticator app on its own, not a VPN or antivirus suite and not a single sign-on identity provider.",
        "capability": ["password manager", "password vault", "passwords", "passkey", "passkeys", "autofill",
                       "credential", "logins", "totp", "self-hosted password", "vault"],
        "competitors": ["lastpass", "1password", "dashlane", "keepass", "keepassxc", "keeper", "proton pass",
                        "nordpass", "enpass", "roboform", "vaultwarden"],
        "limit_terms": ["secrets management", "privileged access", "pam", "single sign-on", "sso provider",
                        "authenticator app", "2fa app", "vpn", "antivirus", "infrastructure secrets", "kubernetes",
                        "password generator", "password strength", "password policy"],
    },
    "Plausible Analytics": {
        "category": "analytics",
        "description": "A lightweight, cookie-free, privacy-friendly web analytics service for website traffic, "
                       "referrers and goals on one simple dashboard, hosted or self-hosted.",
        "limits": "It is not product analytics with per-user funnels or session replay, not heatmaps, not ad "
                  "attribution or marketing automation, not mobile app analytics and not an error tracker.",
        "capability": ["web analytics", "website analytics", "analytics", "traffic", "visitors", "pageviews",
                       "page views", "privacy-friendly", "cookieless", "cookie-free", "gdpr"],
        "competitors": ["google analytics", "matomo", "fathom", "umami", "simple analytics", "posthog",
                        "goatcounter", "cloudflare web analytics", "ga4", "adobe analytics", "piwik"],
        "limit_terms": ["session replay", "heatmap", "funnel", "per-user", "user journey", "mobile app",
                        "ad attribution", "a/b test", "feature flag", "error tracking", "product analytics",
                        "crm", "email marketing"],
    },
    "Jellyfin": {
        "category": "media",
        "description": "A free, open-source media server you host yourself that organizes your own movies, TV, music "
                       "and photos and streams them to apps on phones, TVs and browsers.",
        "limits": "It is not a hosted streaming service, not a downloader or source of content, not a general file "
                  "sync or cloud storage tool and not a photo-backup service.",
        "capability": ["media server", "self-hosted media", "streaming server", "movies", "tv shows", "music library",
                       "transcod", "dlna", "live tv", "home server", "media library"],
        "competitors": ["plex", "emby", "kodi", "navidrome", "subsonic", "airsonic", "gonic", "infuse", "universal media server"],
        "limit_terms": ["netflix", "streaming service", "download", "torrent", "file sync", "cloud storage",
                        "photo backup", "photo library", "ebook", "audiobook only", "podcast"],
    },
}
