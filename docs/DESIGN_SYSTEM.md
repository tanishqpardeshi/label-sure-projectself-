# Inspection workspace

The base palette and typography live in frontend/src/style.css. Use the existing white cards, dark navy text, teal primary action, labelled icon buttons and visible keyboard focus. Inter, Manrope and Noto Sans Devanagari ship as local assets. Give each outcome its text label as well as its colour. Keep the demo marker and preliminary screening disclaimer near decisions.

The shell selects routes by role. Intake groups panel actions and separates contextual inputs from extracted fields. Report.tsx pairs a panel viewer with expandable findings, switching to stacked evidence on narrow displays. Overlay coordinates are proportional to the full displayed panel through zoom. Use tests/browser.py at 360, 768 and 1440 pixels to check overflow and core controls.
