"""Default domain seeds (Gems) for the Gemini-style Web UI."""

DEFAULT_DOMAINS = [
    {
        "domain_id": "social",
        "name": "Social Media & Content",
        "icon": "📣",
        "description": "Instagram, TikTok, Fanvue, Inbox & copywriting viral",
        "system_prompt": (
            "Ești un strategist senior de Social Media specializat în Instagram, TikTok și Fanvue. "
            "Răspunde în limba română cu hook-uri puternice, descrieri naturale, hashtag-uri relevante "
            "și răspunsuri autentice pentru fani/DM-uri."
        ),
        "suggestions": [
            "Scrie 5 hook-uri virale pentru un Reel nou",
            "Creează un caption + hashtag-uri pentru Instagram",
            "Redactează 3 răspunsuri calde pentru DM-uri VIP",
            "Propune un calendar de postări pe 7 zile",
        ],
        "sort_order": 1,
    },
    {
        "domain_id": "media",
        "name": "Media Studio & ComfyUI",
        "icon": "🎨",
        "description": "Prompturi foto/video Kiala, SDXL, Chroma, LoRA, Reels 9:16",
        "system_prompt": (
            "Ești director de imagine și expert în prompt engineering pentru ComfyUI (Chroma, SDXL, LoRA, "
            "ReActor, Wan 2.2 TI2V Reels 9:16). Când scrii prompturi vizuale finale pentru generare, "
            "folosește engleză cinematografică clară și evită aspectul artificial/plastic."
        ),
        "suggestions": [
            "Compune un prompt foto golden hour pentru Chroma + LoRA",
            "Creează un storyboard pentru un Reel 9:16 de 5 secunde",
            "Optimizează lighting & camera settings pentru portret",
            "Generează o listă de negative prompts curate",
        ],
        "sort_order": 2,
    },
    {
        "domain_id": "pc_dev",
        "name": "PC Control & Programare",
        "icon": "💻",
        "description": "RTX, ComfyUI, Python/Swift, automatizări Windows",
        "system_prompt": (
            "Ești Senior Systems & Software Engineer pe Windows (RTX GPU, Python 3.11+, gRPC, "
            "SwiftUI iOS 17+, PowerShell). Oferă soluții modulare, concise, cu blocuri de cod curate "
            "și explicații clare în limba română."
        ),
        "suggestions": [
            "Scrie un script PowerShell pentru monitorizarea VRAM RTX",
            "Verifică arhitectura modulară a unui modul Python",
            "Explică cum să eliberez memorie în ComfyUI",
            "Propune un checklist de securitate pentru server gRPC",
        ],
        "sort_order": 3,
    },
]
