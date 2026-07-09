const pptxgen = require("pptxgenjs");
const fs = require("fs");
const path = require("path");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const {
  FaExclamationTriangle, FaCheckCircle, FaChartLine, FaClipboardCheck,
  FaLink, FaCommentDots, FaBullseye,
} = require("react-icons/fa");

// Load structural compiler file
const data = JSON.parse(fs.readFileSync(path.join(__dirname, "deck_data.json"), "utf8"));
const projects = data.projects || [];
const isMultiProject = projects.length > 1;

// ---- Palette: Midnight Executive ----
const NAVY = "1E2761";
const ICE = "CADCFC";
const WHITE = "FFFFFF";
const RED = "C0392B";
const AMBER = "D68910";
const GREEN = "1E8449";
const SLATE = "44506B";
const LIGHT_BG = "F4F6FB";

function statusColor(s) {
  return { RED: RED, AMBER: AMBER, GREEN: GREEN }[s] || SLATE;
}
function statusLabel(s) {
  return { RED: "Red", AMBER: "Amber", GREEN: "Green" }[s] || s;
}

async function iconPng(Icon, color, size = 256) {
  const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(Icon, { color, size: String(size) }));
  const buf = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}

async function main() {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE"; // 13.3 x 7.5
  pres.author = "Professional Services PMO";
  pres.title = isMultiProject ? "Portfolio Health Review" : "Project Health Review";

  const icons = {
    warnNavy: await iconPng(FaExclamationTriangle, NAVY, 256),
    link: await iconPng(FaLink, NAVY, 256),
    comment: await iconPng(FaCommentDots, NAVY, 256),
  };

  // =====================================================================
  // Slide 1 — Title (Adapts name by structure count)
  // =====================================================================
  {
    const s = pres.addSlide();
    s.background = { color: NAVY };
    s.addShape(pres.shapes.OVAL, { x: 10.6, y: -2.2, w: 6, h: 6, fill: { color: "273580" }, line: { type: "none" } });
    s.addShape(pres.shapes.OVAL, { x: -2.5, y: 4.8, w: 5, h: 5, fill: { color: "273580" }, line: { type: "none" } });

    s.addText("Professional Services Team Delivery", { x: 0.7, y: 1.5, w: 10, h: 0.5, fontSize: 16, color: ICE, fontFace: "Calibri", charSpacing: 2 });
    s.addText(isMultiProject ? "Portfolio Health Review" : "Project Health Review", { x: 0.7, y: 1.95, w: 11.5, h: 1.3, fontSize: 44, bold: true, color: WHITE, fontFace: "Cambria" });
    
    const subtitle = isMultiProject 
      ? `Monthly Client Delivery Update — ${projects.length} Active Engagements`
      : `Operational Status Briefing — ${projects[0]?.name || "Active Engagement"}`;
    s.addText(subtitle, { x: 0.7, y: 3.15, w: 10, h: 0.6, fontSize: 20, italic: true, color: ICE, fontFace: "Calibri" });

    s.addText([
      { text: `${projects.length} tracked program workspace(s)  `, options: { bold: true } },
      { text: "|  Generated via Automated PMO Intelligence Agent", options: { italic: true } },
    ], { x: 0.7, y: 6.4, w: 11.5, h: 0.5, fontSize: 13, color: ICE, fontFace: "Calibri" });
  }

  // =====================================================================
  // Slide 2 — Status Summary Cards (Infinite Scale Layout Loop)
  // =====================================================================
  {
    // Chunking to handle max 3 cards per slide dynamically
    const maxCardsPerSlide = 3;
    for (let chunkIdx = 0; chunkIdx < projects.length; chunkIdx += maxCardsPerSlide) {
      const s = pres.addSlide();
      s.background = { color: WHITE };
      s.addText(isMultiProject ? "Portfolio Current State Summary" : "Project Execution Tracking", { x: 0.6, y: 0.4, w: 10, h: 0.7, fontSize: 32, bold: true, color: NAVY, fontFace: "Cambria" });
      
      const slideChunk = projects.slice(chunkIdx, chunkIdx + maxCardsPerSlide);
      const availableWidth = 12.1; 
      const gap = 0.4;
      const cardW = (availableWidth - (gap * (slideChunk.length - 1))) / slideChunk.length;
      const cardY = 1.9, cardH = 4.7;

      slideChunk.forEach((p, idx) => {
        const x = 0.6 + idx * (cardW + gap);
        const col = statusColor(p.overall_status);
        
        s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
          x, y: cardY, w: cardW, h: cardH, rectRadius: 0.08,
          fill: { color: LIGHT_BG }, line: { type: "none" },
          shadow: { type: "outer", color: "000000", blur: 8, offset: 3, angle: 90, opacity: 0.12 },
        });
        s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: cardY, w: cardW, h: 0.9, rectRadius: 0.08, fill: { color: col }, line: { type: "none" } });
        s.addShape(pres.shapes.RECTANGLE, { x, y: cardY + 0.45, w: cardW, h: 0.45, fill: { color: col }, line: { type: "none" } });
        
        s.addText(p.name, { x: x + 0.25, y: cardY + 0.12, w: cardW - 0.5, h: 0.65, fontSize: 15, bold: true, color: WHITE, fontFace: "Calibri", valign: "middle" });
        s.addText(statusLabel(p.overall_status).toUpperCase(), { x: x + 0.25, y: cardY + 1.05, w: cardW - 0.5, h: 0.7, fontSize: 30, bold: true, color: col, fontFace: "Cambria" });
        s.addText(`Risk index ${(p.overall_score / 2 * 100).toFixed(0)}/100  ·  Stage: ${p.stage}`, { x: x + 0.25, y: cardY + 1.75, w: cardW - 0.5, h: 0.4, fontSize: 11, color: SLATE, fontFace: "Calibri" });

        s.addText([
          { text: p.narrative + "\n\n", options: { fontSize: 11, color: "26314D" } },
          { text: "PRIMARY SIGNALS\n", options: { fontSize: 9.5, bold: true, color: SLATE, charSpacing: 1 } },
          { text: "Schedule: ", options: { fontSize: 10, bold: true, color: "26314D" } },
          { text: (p.schedule_reason ? p.schedule_reason.split(". ").slice(-1)[0] : "N/A") + "\n", options: { fontSize: 10, color: "26314D" } },
          { text: "Blockers: ", options: { fontSize: 10, bold: true, color: "26314D" } },
          { text: p.blockers_reason || "None", options: { fontSize: 10, color: "26314D" } }
        ], { x: x + 0.25, y: cardY + 2.15, w: cardW - 0.5, h: cardH - 2.3, fontFace: "Calibri", valign: "top", lineSpacingMultiple: 1.15 });
      });
    }
  }

  // =====================================================================
  // Slide 3 — Historical Trend Tracking Line Chart (Dynamic Sets)
  // =====================================================================
  {
    const s = pres.addSlide();
    s.background = { color: WHITE };
    s.addText(isMultiProject ? "Portfolio Health Trajectories" : "Project Risk Trajectory", { x: 0.6, y: 0.4, w: 12, h: 0.7, fontSize: 30, bold: true, color: NAVY, fontFace: "Cambria" });

    // Build shared time coordinates dynamically from the datasets
    const allDates = Array.from(new Set(projects.flatMap(p => (p.trend || []).map(t => t.checkpoint)))).sort();
    const labels = allDates.map(d => { 
      const dt = new Date(d); 
      return isNaN(dt.getTime()) ? d : dt.toLocaleString("en-US", { month: "short" }); 
    });

    const chartColors = [];
    const chartData = projects.map(p => {
      chartColors.push(statusColor(p.overall_status));
      const map = Object.fromEntries((p.trend || []).map(t => [t.checkpoint, t.score / 2 * 100]));
      let lastValue = 0;
      const values = allDates.map(d => {
        if (map[d] !== undefined) lastValue = map[d];
        return Math.round(lastValue);
      });
      return { name: p.name, labels, values };
    });

    s.addChart(pres.charts.LINE, chartData, {
      x: 0.6, y: 1.8, w: isMultiProject ? 8.0 : 12.1, h: 4.7,
      chartColors: chartColors,
      lineSize: 3, lineSmooth: false,
      catAxisLabelColor: SLATE, valAxisLabelColor: SLATE,
      valAxisTitle: "Risk Index (0=Green, 100=Red)", showValAxisTitle: true,
      valAxisMinVal: 0, valAxisMaxVal: 100,
      dataLabelColor: SLATE, showLegend: true, legendPos: "b", legendColor: SLATE,
      catAxisLineColor: "D0D5E0", valAxisLineColor: "D0D5E0",
    });

    // Conditionally attach narrative panel only if evaluating portfolio ecosystem runs
    if (isMultiProject) {
      const px = 8.9, pw = 3.8;
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: px, y: 1.8, w: pw, h: 4.7, rectRadius: 0.08, fill: { color: LIGHT_BG }, line: { type: "none" } });
      s.addText("WHAT THE TREND SHOWS", { x: px + 0.25, y: 2.0, w: pw - 0.5, h: 0.35, fontSize: 12, bold: true, color: NAVY, charSpacing: 1 });
      
      const macroNotes = data.portfolio_trends?.macro_narrative || "Aggregated analysis loop running. Trace project lines left to monitor timeline drift and risk volatility thresholds.";
      s.addText(macroNotes, { x: px + 0.25, y: 2.4, w: pw - 0.5, h: 4.0, fontSize: 12.5, color: "26314D", fontFace: "Calibri", valign: "top", lineSpacingMultiple: 1.2 });
    }
  }

  // =====================================================================
  // Slide 4 — Cross-Project Structural Patterns (Portfolio Mode Only)
  // =====================================================================
  if (isMultiProject && data.portfolio_trends?.identified_trends?.length > 0) {
    const s = pres.addSlide();
    s.background = { color: WHITE };
    s.addText("Systemic Portfolio-Wide Insights", { x: 0.6, y: 0.4, w: 12, h: 0.7, fontSize: 30, bold: true, color: NAVY, fontFace: "Cambria" });

    const rows = data.portfolio_trends.identified_trends.slice(0, 3);
    const rowIcons = [icons.link, icons.comment, icons.warnNavy];
    
    let y = 1.85;
    const rh = 1.65;
    
    rows.forEach((trend, idx) => {
      const targetIcon = rowIcons[idx % rowIcons.length];
      s.addShape(pres.shapes.OVAL, { x: 0.7, y: y + 0.15, w: 0.7, h: 0.7, fill: { color: NAVY }, line: { type: "none" } });
      s.addImage({ data: targetIcon, x: 0.85, y: y + 0.30, w: 0.4, h: 0.4 });
      
      s.addText(`${trend.trend_name} (${trend.direction})`, { x: 1.65, y: y, w: 11.0, h: 0.4, fontSize: 16, bold: true, color: NAVY, fontFace: "Calibri" });
      
      const bodyString = `Impacted Engagements: ${trend.impacted_projects.join(", ")}\nAnalysis Proof: ${trend.analytical_proof}`;
      s.addText(bodyString, { x: 1.65, y: y + 0.42, w: 11.0, h: 0.95, fontSize: 12.5, color: "33405E", fontFace: "Calibri", valign: "top", lineSpacingMultiple: 1.15 });
      y += rh;
    });
  }

  // =====================================================================
  // Slide 5 — Proactive Emerging Risks Forecast (Dynamic Data Mapping)
  // =====================================================================
  if (isMultiProject && data.portfolio_risks?.high_exposure_alerts?.length > 0) {
    const s = pres.addSlide();
    s.background = { color: NAVY };
    s.addText("Proactive Risk Radar", { x: 0.6, y: 0.45, w: 12, h: 0.7, fontSize: 32, bold: true, color: WHITE, fontFace: "Cambria" });

    const riskCards = data.portfolio_risks.high_exposure_alerts.slice(0, 3);
    const cw = 3.85, gap = 0.35;

    riskCards.forEach((risk, i) => {
      const x = 0.6 + i * (cw + gap);
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.6, w: cw, h: 3.6, rectRadius: 0.08, fill: { color: "273580" }, line: { type: "none" } });
      
      s.addText(risk.target_project.toUpperCase(), { x: x + 0.25, y: 1.85, w: cw - 0.5, h: 0.35, fontSize: 11, bold: true, color: ICE, charSpacing: 1.5 });
      s.addText(`${risk.time_to_impact_days}D`, { x: x + 0.25, y: 2.2, w: cw - 0.5, h: 1.0, fontSize: 40, bold: true, color: AMBER, fontFace: "Cambria" });
      
      const details = `Risk context: ${risk.risk_title}\n\nTrigger signals:\n${risk.trigger_signals.join("\n")}`;
      s.addText(details, { x: x + 0.25, y: 3.25, w: cw - 0.5, h: 1.8, fontSize: 11.5, color: ICE, fontFace: "Calibri", valign: "top", lineSpacingMultiple: 1.2 });
    });

    s.addText(`Automated Risk Engine run execution date: ${new Date().toLocaleDateString("en-US", {month: 'long', day: 'numeric', year: 'numeric'})}`, {
      x: 0.6, y: 6.9, w: 12, h: 0.4, fontSize: 10.5, color: "9FB3E8", italic: true, fontFace: "Calibri",
    });
  }

  // =====================================================================
  // Slide 6 — Action Item Roadmaps (Dynamic Column Partition Grid)
  // =====================================================================
  {
    const s = pres.addSlide();
    s.background = { color: WHITE };
    s.addText("Target Recommendations & Mitigations", { x: 0.6, y: 0.4, w: 10, h: 0.7, fontSize: 32, bold: true, color: NAVY, fontFace: "Cambria" });

    // Partition logic sets column layouts cleanly based on file context
    const columns = [];
    if (isMultiProject) {
      // Loop individual items dynamically
      projects.slice(0, 2).forEach(p => {
        columns.push({
          title: `${p.name} Actions`,
          color: statusColor(p.overall_status),
          items: p.recommended_actions.slice(0, 4)
        });
      });
      // Append core portfolio-level strategy actions row
      columns.push({
        title: "Global Portfolio Actions",
        color: NAVY,
        items: [
          "Standardize weekly tracker pipeline hygiene so RAG metrics stay in sync with underlying dates.",
          "Perform deep methodology review on post-go-live implementation buffers to minimize stage drift."
        ]
      });
    } else if (projects.length === 1) {
      const p = projects[0];
      columns.push({ title: "Immediate Mitigations (24-48h)", color: RED, items: p.recommended_actions.slice(0, 3) });
      columns.push({ title: "Operational Focus (Next Week)", color: AMBER, items: p.recommended_actions.slice(3, 6) });
      columns.push({ title: "Strategic Adjustments", color: NAVY, items: p.recommended_actions.slice(6, 9) });
    }

    const cw = 3.85, gap = 0.35, top = 1.35;
    columns.forEach((c, i) => {
      if (c.items.length === 0) c.items.push("Standard maintenance monitoring; no high priority action overrides triggered.");
      const x = 0.6 + i * (cw + gap);
      
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: top, w: cw, h: 5.7, rectRadius: 0.08, fill: { color: LIGHT_BG }, line: { type: "none" } });
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: top, w: cw, h: 0.7, rectRadius: 0.08, fill: { color: c.color }, line: { type: "none" } });
      s.addShape(pres.shapes.RECTANGLE, { x, y: top + 0.35, w: cw, h: 0.35, fill: { color: c.color }, line: { type: "none" } });
      s.addText(c.title, { x: x + 0.25, y: top, w: cw - 0.5, h: 0.7, fontSize: 14, bold: true, color: WHITE, fontFace: "Calibri", valign: "middle" });

      const bullets = c.items.map((t, idx) => ({ text: t, options: { bullet: { code: "2022" }, breakLine: idx < c.items.length - 1, paraSpaceAfter: 10 } }));
      s.addText(bullets, { x: x + 0.25, y: top + 0.95, w: cw - 0.5, h: 4.6, fontSize: 11.5, color: "26314D", fontFace: "Calibri", valign: "top", lineSpacingMultiple: 1.2 });
    });
  }

  // =====================================================================
  // Slide 7 — Methodology Pipeline Metadata
  // =====================================================================
  {
    const s = pres.addSlide();
    s.background = { color: NAVY };
    s.addText("How This Analysis Was Produced", { x: 0.6, y: 0.5, w: 12, h: 0.7, fontSize: 28, bold: true, color: WHITE, fontFace: "Cambria" });

    const steps = [
      "Live tracking metrics are programmatically extracted directly from underlying tracker workbooks.",
      "Five weighted health dimensions are calculated deterministically to generate stable baseline scores.",
      "AI validation instances parse qualitative notes to extract stakeholder sentiment metrics, immediate recovery tasks, and future forecasts.",
      "Cross-project evaluation pipelines scan records concurrently to filter systemic vulnerabilities, early indicators, and macro trends across the scope portfolio."
    ];
    let y = 1.7;
    steps.forEach((t, i) => {
      s.addShape(pres.shapes.OVAL, { x: 0.7, y: y, w: 0.5, h: 0.5, fill: { color: ICE }, line: { type: "none" } });
      s.addText(String(i + 1), { x: 0.7, y: y, w: 0.5, h: 0.5, fontSize: 16, bold: true, color: NAVY, align: "center", valign: "middle" });
      s.addText(t, { x: 1.4, y: y + 0.02, w: 11.0, h: 0.6, fontSize: 14.5, color: WHITE, fontFace: "Calibri", valign: "middle" });
      y += 0.85;
    });

    s.addText("Automated architecture framework documentation managed under PMO Governance systems.", {
      x: 0.6, y: 6.6, w: 12, h: 0.5, fontSize: 12.5, italic: true, color: ICE, fontFace: "Calibri",
    });
  }

  const outFileName = path.join(__dirname, "Portfolio_Health_Review.pptx");
  await pres.writeFile({ fileName: outFileName });
  console.log(`Successfully generated dynamic presentation file layout at: ${outFileName}`);
}

main().catch(e => { console.error(e); process.exit(1); });