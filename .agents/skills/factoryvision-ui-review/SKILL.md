---
name: factoryvision-ui-review
description: Review FactoryVision's Streamlit interface on desktop and phone layouts, including Greek and English, light and dark, keyboard access, unavailable models and local axe-core results. Use on UI changes or an explicit accessibility review.
---

# Workbench review

Read the [interface contract](../../../docs/interface.md) and
[developer preview guide](../../../docs/development.md#accessibility-preview).
Use a fresh synthetic session. For an installed-wheel review use the installed
app separately. The axe preview verifies the editable checkout.

1. Check actual callable browser tools, use the local browser skill and report
   local installation, session functionality and Chrome connection separately.
   Confirm the active page and actual CSS viewport. Restore size overrides.
2. Start on Overview. Check navigation and heading focus, the compact picker
   or sidebar if present, keyboard order and visible focus at 1440 × 900 and
   390 × 844. In Inspect upload a generated frame, check preview, enlargement,
   brightness, unavailable Run, language and theme changes, then clear it.
   Check relevant role restrictions and unsaved state. Leave Camera off.
3. For each changed state record the page, language, theme, dimensions, rule
   IDs and counts. Use **Locate** for affected controls. Scan again after
   resizing and after changes that bypass a full render. Separate violations,
   manual checks and unavailable scans. Do not retain DOM content or user files.
4. Distinguish a browser-exposed name from actual NVDA speech. Keep genuine
   zoom, physical touch, embedded frames and attended announcements explicit
   when unverified. Report actionable findings with reproduction and priority.
