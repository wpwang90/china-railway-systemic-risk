from pathlib import Path
import re
from html import escape

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.section import WD_SECTION
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn, nsdecls


BASE = Path("/Users/Astro1/Documents/Codex/2026-06-16/files-mentioned-by-the-user-manuscriptrev0616")
OUT = BASE / "outputs" / "rewritten_manuscript_nature_cities"
FIG = BASE / "outputs" / "nature_cities_city_figures_v2"
OUT.mkdir(parents=True, exist_ok=True)


FIGURES = {
    "fig1": FIG / "fig1_v2_urban_rail_connectivity_framework.png",
    "fig2": FIG / "fig2_v2_city_hotspot_shift_and_contributions.png",
    "fig3": FIG / "fig3_v2_service_flow_cascading_mechanisms.png",
    "fig4": FIG / "fig4_v2_city_inequality_gdp_and_service_loss.png",
    "fig5": FIG / "fig5_v2_multihazard_adaptation_strategy.png",
}


def set_run_font(run, name="Calibri", size=None, bold=None, italic=None, color=None):
    run.font.name = name
    run._element.rPr.rFonts.set(qn("w:ascii"), name)
    run._element.rPr.rFonts.set(qn("w:hAnsi"), name)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    if color is not None:
        run.font.color.rgb = RGBColor.from_string(color)


def add_page_number(paragraph):
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = paragraph.add_run()
    fld_char1 = OxmlElement("w:fldChar")
    fld_char1.set(qn("w:fldCharType"), "begin")
    instr_text = OxmlElement("w:instrText")
    instr_text.set(qn("xml:space"), "preserve")
    instr_text.text = "PAGE"
    fld_char2 = OxmlElement("w:fldChar")
    fld_char2.set(qn("w:fldCharType"), "end")
    run._r.append(fld_char1)
    run._r.append(instr_text)
    run._r.append(fld_char2)


def configure_document(doc):
    section = doc.sections[0]
    section.top_margin = Inches(1)
    section.bottom_margin = Inches(1)
    section.left_margin = Inches(1)
    section.right_margin = Inches(1)
    section.header_distance = Inches(0.492)
    section.footer_distance = Inches(0.492)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Calibri"
    normal._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
    normal._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
    normal.font.size = Pt(11)
    normal.paragraph_format.space_after = Pt(8)
    normal.paragraph_format.line_spacing = 1.25

    for name, size, color, before, after in [
        ("Heading 1", 16, "2E74B5", 18, 10),
        ("Heading 2", 13, "2E74B5", 12, 6),
        ("Heading 3", 12, "1F4D78", 8, 4),
    ]:
        style = styles[name]
        style.font.name = "Calibri"
        style._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
        style._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor.from_string(color)
        style.font.bold = True
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)

    footer = section.footer.paragraphs[0]
    add_page_number(footer)


def add_title_block(doc):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(4)
    run = p.add_run("Climate hazards amplify systemic railway service risks across Chinese cities")
    set_run_font(run, size=20, bold=True, color="0B2545")

    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(14)
    run = p.add_run("Article draft")
    set_run_font(run, size=11, italic=True, color="555555")

    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(12)
    run = p.add_run("Author list, affiliations and correspondence to be updated.")
    set_run_font(run, size=10, color="555555")


def add_para(doc, text, style=None, italic=False):
    p = doc.add_paragraph(style=style)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    run = p.add_run(text)
    set_run_font(run, italic=italic)
    return p


FORMULA_TEXT = {
    "x_2025 = x_y * CPI_2025 / CPI_y": "x₂₀₂₅ = xᵧ × CPI₂₀₂₅ / CPIᵧ",
    "L_e^0 = sum_t w_t * I(e in p_t^0)": "Lₑ⁰ = ∑ₜ wₜ I(e ∈ pₜ⁰)",
    "q_t = seats_type(t) * occ_type(t)": "qₜ = seats_type(t) × occ_type(t)",
    "VOT_i = wage_i,2025 / H_work": "VOTᵢ = wageᵢ,₂₀₂₅ / H_work",
    "RC_e = L_e * c_r(e),2025 * m_track(e) * m_struct(e) + S_e * c_station(e),2025": "RCₑ = Lₑ cᵣ(e),₂₀₂₅ m_track(e) m_struct(e) + Sₑ c_station(e),₂₀₂₅",
    "PLP_i = sum_{e: i(e)=i} RC_e * z_e": "PLPᵢ = ∑_{e: i(e)=i} RCₑ zₑ",
    "PL_i,h = sum_{e: i(e)=i} RC_e * rho_e,h": "PLᵢ,ₕ = ∑_{e: i(e)=i} RCₑ ρₑ,ₕ",
    "rho_e,h = exposure_e,h * vuln_h(intensity_e,h)": "ρₑ,ₕ = exposureₑ,ₕ × vulnₕ(intensityₑ,ₕ)",
    "d_e,river = max(0, depth_e,river - depth_adapt_e)": "dₑ,river = max(0, depthₑ,river − depth_adaptₑ)",
    "rho_e,river = min(1, alpha_i * f_depth(d_e,river))": "ρₑ,river = min(1, αᵢ f_depth(dₑ,river))",
    "rho_e,coast = f_coast(depth_or_class_e,RH2025)": "ρₑ,coast = f_coast(depth_or_classₑ,RH2025)",
    "rho_e,slide = min(1, S_e * F_e * beta_slide)": "ρₑ,slide = min(1, Sₑ Fₑ β_slide)",
    "Expose_i,h = I(sum_{e in i} I(rho_e,h > 0) > 0)": "Exposeᵢ,ₕ = I(∑_{e∈i} I(ρₑ,ₕ > 0) > 0)",
    "ServiceExpose_i,h = sum_{t: p_t^0 intersects E_i,h} w_t": "ServiceExposeᵢ,ₕ = ∑_{t: pₜ⁰ ∩ Eᵢ,ₕ ≠ ∅} wₜ",
    "C'_e,h = C_e * (1 - rho_e,h)": "C′ₑ,ₕ = Cₑ(1 − ρₑ,ₕ)",
    "C_e = lambda * L_e^0": "Cₑ = λLₑ⁰",
    "p_t^a feasible if connected, class-compatible, T(p_t^a) <= gamma*T(p_t^0), and load_e + w_t <= C'_e,h for all e in p_t^a": "pₜᵃ feasible if connected, class-compatible, T(pₜᵃ) ≤ γT(pₜ⁰), and loadₑ + wₜ ≤ C′ₑ,ₕ for all e ∈ pₜᵃ",
    "load'_e = load_e - removed_load_e + rerouted_load_e": "load′ₑ = loadₑ − removed_loadₑ + rerouted_loadₑ",
    "sigma_t = 0 if unaffected; 1 if cancelled; (T(p_t^a)-T(p_t^0))/T(p_t^0) if rerouted": "σₜ = 0 if unaffected; 1 if cancelled; [T(pₜᵃ) − T(pₜ⁰)] / T(pₜ⁰) if rerouted",
    "SLP_i = sum_{t affected by stress test in i} q_t * D_t * sigma_t * v_pkm,2025": "SLPᵢ = ∑_{t affected by stress test in i} qₜDₜσₜv_pkm,₂₀₂₅",
    "SL_i,h = sum_{t affected by hazard h in i} q_t * D_t * sigma_t,h * v_pkm,2025": "SLᵢ,ₕ = ∑_{t affected by hazard h in i} qₜDₜσₜ,ₕv_pkm,₂₀₂₅",
    "DeltaT_t = T(p_t^a)-T(p_t^0) if rerouted; H_h if cancelled": "ΔTₜ = T(pₜᵃ) − T(pₜ⁰) if rerouted; Hₕ if cancelled",
    "ILP_i = sum_{t affected by stress test in i} q_t * VOT_dest(t),2025 * DeltaT_t": "ILPᵢ = ∑_{t affected by stress test in i} qₜVOT_dest(t),₂₀₂₅ΔTₜ",
    "IL_i,h = sum_{t affected by hazard h in i} q_t * VOT_dest(t),2025 * DeltaT_t,h * N_h": "ILᵢ,ₕ = ∑_{t affected by hazard h in i} qₜVOT_dest(t),₂₀₂₅ΔTₜ,ₕNₕ",
    "share_i,m = loss_i,m / sum_i loss_i,m": "shareᵢ,ₘ = lossᵢ,ₘ / ∑ᵢ lossᵢ,ₘ",
    "AssetIndex_i = percentile(log(1 + max_h PL_i,h))": "AssetIndexᵢ = percentile[log(1 + maxₕ PLᵢ,ₕ)]",
    "ServiceIndex_i = 0.5*percentile(log(1 + max_h SL_i,h)) + 0.5*percentile(log(1 + max_h IL_i,h))": "ServiceIndexᵢ = 0.5 percentile[log(1 + maxₕ SLᵢ,ₕ)] + 0.5 percentile[log(1 + maxₕ ILᵢ,ₕ)]",
}


def add_formula(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(8)
    display = FORMULA_TEXT.get(text, text)
    math_xml = (
        f'<m:oMathPara {nsdecls("m")}>'
        f'<m:oMath><m:r><m:rPr><m:sty m:val="p"/></m:rPr>'
        f'<m:t>{escape(display)}</m:t></m:r></m:oMath>'
        f'</m:oMathPara>'
    )
    p._p.append(parse_xml(math_xml))
    return p


def add_bullet(doc, text):
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(4)
    run = p.add_run(text)
    set_run_font(run)
    return p


def add_heading(doc, text, level=1):
    p = doc.add_heading(text, level=level)
    return p


def add_figure(doc, key, caption):
    doc.add_paragraph()
    fig_path = FIGURES[key]
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    run.add_picture(str(fig_path), width=Inches(6.5))
    p.paragraph_format.keep_with_next = True
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    cap.paragraph_format.space_before = Pt(3)
    cap.paragraph_format.space_after = Pt(10)
    r = cap.add_run(caption)
    set_run_font(r, size=9)


def apply_superscript_citations(doc):
    pattern = re.compile(r"(?<=[A-Za-z\\)])(\\d+(?:-\\d+)?(?:,\\d+(?:-\\d+)?)*)")
    in_references = False
    for p in doc.paragraphs:
        if p.text.strip() == "References":
            in_references = True
        if in_references:
            continue
        if not p.runs:
            continue
        text = p.text
        if not pattern.search(text):
            continue
        style = p.style
        align = p.alignment
        fmt = p.paragraph_format
        props = {
            "space_before": fmt.space_before,
            "space_after": fmt.space_after,
            "line_spacing": fmt.line_spacing,
            "left_indent": fmt.left_indent,
            "right_indent": fmt.right_indent,
            "first_line_indent": fmt.first_line_indent,
        }
        for run in list(p.runs):
            run._element.getparent().remove(run._element)
        pos = 0
        for m in pattern.finditer(text):
            if m.start() > pos:
                r = p.add_run(text[pos:m.start()])
                set_run_font(r)
            r = p.add_run(m.group(0))
            set_run_font(r, size=8)
            r.font.superscript = True
            pos = m.end()
        if pos < len(text):
            r = p.add_run(text[pos:])
            set_run_font(r)
        p.style = style
        p.alignment = align
        for k, v in props.items():
            if v is not None:
                setattr(p.paragraph_format, k, v)


def build_doc():
    doc = Document()
    configure_document(doc)
    add_title_block(doc)

    add_heading(doc, "Abstract", 1)
    add_para(
        doc,
        "Climate risks to railways are often measured as damage to exposed assets, but systemic railway risk emerges when local failures propagate through scheduled services, network capacity and passenger time costs. Cities experience this disruption through the loss of services that connect people to jobs, education, care and other cities. This distinction between asset exposure and system-wide service dependence is central to urban climate resilience. Here we ask a city-systems question: if railway assets in a city are damaged under a maximum-disruption stress test, how different are the resulting physical asset loss, network service loss and passenger time-cost loss? We reconstruct China’s passenger rail service system across 367 cities, 90,029 rail-grid cells and 1,235 intercity service links, and separate physical loss potential (PLP), systemic loss potential (SLP) and infrastructure-service loss potential (ILP) from disaster-conditioned physical loss (PL), systemic loss (SL) and infrastructure-service loss (IL). PLP, SLP and ILP are therefore not expected annual losses; they are city-initiated maximum-damage scenarios used to reveal where structural assets, service functions and passenger time costs would fail most severely. Before imposing specific hazards, the top 30 cities account for about one quarter of national PLP, SLP and ILP, but the geography of service loss differs from the geography of assets: PLP-SLP and SLP-ILP are strongly correlated across cities (R = 0.74 and 0.83) yet identify different urban functions. Service-flow simulations reveal the mechanism of this mismatch. Only 8.1% of affected train legs are rerouted, whereas 52.9% are cancelled by travel-time constraints and 31.1% by capacity constraints. Under late-century SSP245 single-hazard events, river flooding, coastal flooding and landslides expose 39.2%, 18.0% and 40.3% of cities, respectively; top-ten cities concentrate 29-52% of hazard-specific IL. Adaptation priorities are therefore unequal and function-specific: 18.5% of cities require protection of critical corridors, 5.2% require redundancy improvement, 5.7% require asset hardening and 70.6% are suited to monitoring and maintenance. These results recast railway adaptation as a systemic urban service-equity problem rather than only an infrastructure-damage problem."
    )

    add_heading(doc, "Introduction", 1)
    add_para(
        doc,
        "Railways are a central infrastructure of long-distance mobility and low-carbon intercity transport. They support labour markets, tourism, education, medical access and regional integration, while also shaping how urban systems connect across national territory1,2. China provides an instructive case because its passenger rail system links megacity regions, inland hubs and mountainous corridors while carrying a large share of national passenger turnover2."
    )
    add_para(
        doc,
        "Climate change threatens this system through multiple natural hazards, including extreme precipitation, river flooding, coastal flooding and rainfall-triggered landslides3-8. Physical damage to tracks, bridges, stations and related assets is the initiating shock, a focus that has motivated global and sector-specific assessments of transport infrastructure exposure9-12. Yet the urban risk is systemic. A failed segment can remove scheduled train services, force rerouting onto already busy corridors, create capacity bottlenecks and generate passenger delays or cancellations far from the initial point of failure. The same physical exposure can therefore produce very different urban consequences depending on network position, service intensity, operational redundancy and the socioeconomic functions carried by the rail service13-17."
    )
    add_para(
        doc,
        "Existing large-scale transport-risk studies have substantially advanced the mapping of asset exposure and direct economic damage9-12,32. Feature-based infrastructure data, depth-damage curves and type-specific reconstruction costs now allow transport-risk assessments to move beyond coarse land-cover exposure. Yet asset damage is still only the first layer of urban railway risk. Cities are not only places where railway assets are located; they are origins, destinations and transfer nodes whose economic and social functions depend on reliable passenger services. Urban climate-risk studies increasingly show that exposure, service dependence and adaptive capacity need not be aligned18-20. Evaluating only direct asset damage can therefore misidentify where adaptation is most urgent and can obscure cities whose physical exposure is moderate but whose service dependence is high."
    )
    add_para(
        doc,
        "We address this gap by developing a city-scale, service-flow framework for China’s passenger railway system. The framework asks an operational question at the centre of urban service resilience: once assets fail, how much scheduled passenger service can the residual railway system still carry? It builds on transport-network resilience studies that distinguish topological failure from load, efficiency and rerouting constraints13-17. The scientific question is deliberately narrow: when railway assets in a city are damaged under a maximum-disruption stress test, does the city that contains the largest physical loss also create the largest national service loss and passenger time-cost loss? To answer this, we separate three loss-potential dimensions before a specific hazard is imposed: PLP, the replacement value of rail assets damaged in the initiating city; SLP, the monetized loss of scheduled passenger-service capacity that cannot be accommodated by the residual network; and ILP, the passenger time-loss cost associated with delayed, rerouted or cancelled services. We then evaluate disaster-conditioned PL, SL and IL under independently modelled river flooding, coastal flooding and landslides. This separation responds directly to the need to distinguish maximum-damage stress-test quantities from hazard-conditioned loss outcomes."
    )
    add_para(
        doc,
        "The study makes three contributions. First, it reconstructs a national passenger-rail service geography using railway infrastructure, station locations and 12306 scheduled train services21,22. Second, it replaces a purely topological cascade interpretation with a capacity-constrained service-flow model that explicitly accounts for rerouting, topological disconnection, travel-time constraints and residual capacity. Third, it translates multi-hazard railway losses into city adaptation priorities, showing where structural protection of assets, functional redundancy of services and socioeconomic exposure diverge. This produces a city-centred risk narrative that is closer to urban adaptation planning than to an infrastructure inventory."
    )

    add_heading(doc, "Results", 1)
    add_heading(doc, "Passenger rail service defines an unequal urban mobility surface", 2)
    add_para(
        doc,
        "We first characterize the passenger service baseline rather than the loss surface. The reconstructed network contains 367 cities and 1,235 city-to-city service links, with an aggregate scheduled service weight of 57,861. The cumulative distribution shows that scheduled passenger rail supply is highly concentrated among a small group of cities (Fig. 1a), and the national map places these high-service cities along dense eastern and central corridors (Fig. 1b). Guangzhou, Dongguan, Zhengzhou, Beijing, Changsha, Chengdu, Shanghai, Shenzhen, Suzhou and Nanjing rank as the ten leading service hubs, combining high stop intensity and station connectivity (Fig. 1c). The strongest intercity links are concentrated within the Yangtze River Delta, Pearl River Delta and Beijing-Tianjin-Hebei region, consistent with the role of these urban agglomerations as dense passenger-service systems (Fig. 1d,e)."
    )
    add_para(
        doc,
        "This baseline is important because later losses are measured against scheduled passenger service rather than observed ticket sales. Service intensity is therefore a supply-side measure: it captures the density and connectivity of scheduled rail services available to cities, not realized ridership. It also reveals an initial urban inequality in railway opportunity: the most connected cities enjoy dense, redundant and multi-directional services, while peripheral cities are tied to a smaller number of corridors. By keeping Fig. 1 focused on service supply alone, the analysis separates baseline mobility structure from the subsequent PLP, SLP and ILP loss framework."
    )
    add_figure(
        doc,
        "fig1",
        "Fig. 1 | Unequal passenger rail service intensity and intercity service structure in China. a, Cumulative distribution of city-level passenger rail service intensity, showing the concentration of scheduled passenger rail supply among a small number of cities. Service intensity is a supply-side timetable indicator derived from scheduled passenger services; it measures the weighted density of scheduled passenger train stops and should be interpreted as service supply rather than observed ridership or ticket sales. b, National map of city-level passenger rail service intensity and major intercity service links. Point colour indicates service intensity, point size indicates city population and blue line width indicates relative scheduled intercity service strength. Taiwan is retained in the national basemap and shown without service data where no matched timetable records are available. c, Ranking of the ten leading passenger rail service hubs. d, Comparison of service intensity and hub-score shares across major urban agglomerations. e, The ten strongest intercity passenger rail links."
    )

    add_heading(doc, "Structural assets and functional services produce different risk geographies", 2)
    add_para(
        doc,
        "We next estimate city-level PLP, SLP and ILP before imposing a specific disaster event. These potentials are maximum-disruption stress-test quantities: for each city, the model asks what happens if the city’s relevant rail assets are damaged and the national passenger service system must absorb or fail under that initiating disruption. The conceptual panel in Fig. 2a makes the distinction explicit. PLP is the replacement cost of damaged rail tracks, bridges and stations within the initiating city. SLP is the monetary value of scheduled passenger train services that cannot be carried by the remaining network. ILP is the passenger time-cost generated by delayed, rerouted or cancelled affected trips. These three dimensions are not additive; they describe different aspects of railway climate risk."
    )
    add_para(
        doc,
        "Potential losses show moderate but not identical concentration. The maps show that PLP, SLP and ILP have related but visibly different geographies (Fig. 2b-d). The top ten cities account for 11.8% of national PLP, 10.5% of national SLP and 10.0% of national ILP, while the top 30 cities account for 25.6%, 25.2% and 25.4%, respectively (Fig. 2e). This similarity in concentration masks different spatial meanings. PLP is tied to physical rail assets and replacement cost, whereas SLP and ILP shift attention toward cities that mediate scheduled service flows. Across cities, log10 PLP and log10 SLP are strongly correlated (R = 0.74, p < 0.01), and log10 SLP and log10 ILP are even more closely related (R = 0.83, p < 0.01) (Fig. 2g,h). These correlations show coupling between structure and function, but they do not imply substitutability. A city can be asset-intensive without being a national service bottleneck, or service-critical without containing the largest physical asset value."
    )
    add_para(
        doc,
        "Urban agglomerations also contribute unevenly to these potentials (Fig. 2f). Among the named clusters, the Yangtze River Delta contributes the largest shares of SLP and ILP, while the Pearl River Delta, Beijing-Tianjin-Hebei and Middle Yangtze also emerge as important service-loss contributors. However, a large share of national potential remains outside the seven named urban clusters, reflecting the national extent of passenger railway services and the importance of interregional corridors. This is a central city-systems result: risk is not located only where assets are expensive, but also where cities act as service relays for other cities."
    )
    add_figure(
        doc,
        "fig2",
        "Fig. 2 | Structural and functional railway loss potentials before imposing a specific disaster event. a, Conceptual distinction among PLP, SLP and ILP. PLP measures the replacement cost of physically damaged rail assets; SLP measures scheduled passenger services that cannot be carried by the network; ILP measures passenger trip time costs caused by delay and cancellation. b-d, City-level PLP, SLP and ILP. The colour classification is based on percentiles of each loss-potential metric, with grey indicating no matched data. e, Top-city concentration of national PLP, SLP and ILP, showing the shares contributed by the top 10 and top 30 cities. f, Urban-cluster contributions to each loss-potential metric. g, Relationship between PLP and SLP across cities, highlighting structural-functional coupling rather than equivalence. h, Relationship between SLP and ILP across cities, showing how functional service loss translates into passenger time-cost exposure. Point size denotes population class."
        "Fig. 2 | Structural and functional railway loss potentials before imposing a specific disaster event. a, Conceptual distinction among PLP, SLP and ILP. These potentials are city-initiated maximum-disruption stress tests rather than expected annual losses. PLP measures the replacement cost of physically damaged rail assets; SLP measures scheduled passenger services that cannot be carried by the network; ILP measures passenger trip time costs caused by delay and cancellation. b-d, City-level PLP, SLP and ILP. The colour classification is based on percentiles of each loss-potential metric, with grey indicating no matched data. e, Top-city concentration of national PLP, SLP and ILP, showing the shares contributed by the top 10 and top 30 cities. f, Urban-cluster contributions to each loss-potential metric. g, Relationship between PLP and SLP across cities, highlighting structural-functional coupling rather than equivalence. h, Relationship between SLP and ILP across cities, showing how functional service loss translates into passenger time-cost exposure. Point size denotes population class."
    )

    add_heading(doc, "Service-flow mechanisms reveal why disruption propagates", 2)
    add_para(
        doc,
        "To address the transparency concerns associated with indirect-loss modelling, we explicitly decompose affected train legs into rerouted and cancelled services (Fig. 3a). Across the simulated disruption set, only 8.1% of affected train legs are rerouted. The remaining affected legs are cancelled because no topologically feasible route exists (7.9%), because a feasible route exceeds the allowed travel-time penalty (52.9%), or because residual line capacity is insufficient after rerouting (31.1%). This decomposition shows that systemic and service losses are not a generic product of disconnected topology; most cancellation is produced by operational constraints."
    )
    add_para(
        doc,
        "The redundancy space further clarifies city differences (Fig. 3b). Cities with high cancelled share and low rerouted share are cancellation-dominated; cities with moderate rerouting but persistent cancellation have limited redundancy; cities with higher rerouted shares show partial or high redundancy. This classification makes the model interpretable and urbanly meaningful: SLP rises when scheduled services cannot be accommodated by the residual network, while ILP rises when those service losses translate into passenger delay, cancellation or rerouting time costs. The city rankings in Fig. 3d-f further separate three quantities that are often conflated: cities with the largest SLP, cities with the largest ILP and cities with the largest number of affected train legs. Redundancy is therefore not simply an engineering property of rail lines; it is a city-level condition that determines whether disruption is absorbed by the network or displaced onto travellers."
    )
    add_para(
        doc,
        "Sensitivity tests indicate that SLP is less parameter-sensitive than ILP (Fig. 3c). Relative to the baseline, national SLP varies from 0.46 to 1.54 across tested service-flow assumptions. National ILP varies more widely, from 0.02 to 6.33 of the baseline, because it depends additionally on passenger occupancy, value of time and recovery duration. We therefore interpret ILP as a partial passenger time-loss proxy rather than a complete welfare or economic-disruption estimate."
    )
    add_figure(
        doc,
        "fig3",
        "Fig. 3 | Service-flow mechanisms behind systemic and infrastructure-service losses. a, National decomposition of affected train legs into rerouted, topological-cancelled, time-constrained cancelled and capacity-constrained cancelled mechanisms. b, City-level rerouted share and cancelled share, with zones indicating cancellation-dominated, limited-rerouting, partial-redundancy and high-redundancy operating regimes. c, Sensitivity of national SLP and ILP to occupancy, value-of-time and recovery-duration assumptions. d-f, Top 20 cities by SLP, ILP and affected train legs, respectively, decomposed by rerouted and cancelled mechanisms. Rerouted services are shown in blue; cancellation mechanisms are shown in orange-red tones."
    )

    add_heading(doc, "Single hazards reveal socioeconomic and service-loss inequalities", 2)
    add_para(
        doc,
        "We then convert potential metrics into hazard-conditioned losses under independent single-hazard events. The workflow in Fig. 4a emphasizes that river flooding, coastal flooding and landslides are not combined as a joint event; each is evaluated as a separate disaster lens. Under late-century SSP245, river flooding exposes 39.2% of cities, 41.1% of population, 41.4% of projected GDP and 37.1% of passenger rail service. Coastal flooding exposes fewer cities (18.0%) but a larger share of passenger rail service relative to its city count (34.9%), indicating concentration in service-dense coastal corridors. Landslides expose 40.3% of cities and 43.7% of passenger rail service (Fig. 4b)."
    )
    add_para(
        doc,
        "Hazard-conditioned losses are highly concentrated. For river flooding, the top ten cities account for 33.4% of PL, 37.1% of SL and 35.1% of IL. Coastal flooding is more concentrated: the top ten cities account for 49.3% of PL, 45.3% of SL and 51.7% of IL. Landslide losses are less concentrated in IL, with the top ten cities contributing 29.3%. This concentration appears in the ranked cumulative IL curves (Fig. 4d), while the urban-cluster panel shows that different hazards concentrate in different city regions rather than following a single national hierarchy (Fig. 4e). GDP-IL correlations are positive for all hazards (R = 0.41 for river flooding, 0.38 for coastal flooding and 0.48 for landslides; all p < 0.01), showing that service-loss costs are systematically higher in economically larger cities, although this should not be read as a complete measure of welfare burden (Fig. 4f-h)."
    )
    add_para(
        doc,
        "The GDP-tier view qualifies this relationship (Fig. 4c). Middle and higher GDP tiers generally show higher exposure rates, but cluster contributions depend on hazard type. Coastal flooding concentrates strongly in coastal urban regions, whereas river flooding and landslides also involve inland and mountainous cities. The resulting inequality is therefore not a single rich-versus-poor gradient. It is a city-service inequality shaped jointly by socioeconomic scale, rail service intensity and hazard geography: economically large cities concentrate monetary time losses, while smaller or inland cities can still be structurally exposed or functionally fragile because they have fewer alternative rail services."
    )
    add_figure(
        doc,
        "fig4",
        "Fig. 4 | City socioeconomic exposure and service-loss inequality under independent single-hazard events. a, Schematic of independent single-hazard loss calculations. River flooding, coastal flooding and landslides are evaluated as separate disaster events; outputs are conditional city-level PL, SL and IL. b, Shares of city count, population, late-century GDP and passenger rail service exposed under each single hazard, showing whether hazards expose people, economic activity and passenger rail service in the same proportions. c, Exposure rates by city GDP tier. d, Cumulative concentration of hazard-specific IL among ranked cities. e, Urban-cluster contributions to hazard-specific IL. f-h, Relationships between projected late-century GDP and IL for river flooding, coastal flooding and landslides. Each point denotes a city; point size indicates population."
    )

    add_heading(doc, "Adaptation priorities separate asset hardening from service equity", 2)
    add_para(
        doc,
        "The final analysis translates the loss framework into city adaptation priorities. We combine a physical asset exposure index, derived from each city’s maximum PL across hazards, with a service-loss criticality index, derived from maximum SL and IL. Crossing these two indices produces four priority types in the adaptation matrix (Fig. 5b), which are then mapped across cities (Fig. 5a). Protect critical corridors identifies cities with both high asset exposure and high service-loss criticality. Improve redundancy identifies cities whose service consequences are high even when physical asset exposure is not. Harden exposed assets identifies cities with high asset exposure but lower service criticality. Monitor and maintain identifies lower-priority cities under the current model."
    )
    add_para(
        doc,
        "The resulting classification is selective. Of 367 cities, 18.5% fall into protect critical corridors, 5.2% into improve redundancy, 5.7% into harden exposed assets and 70.6% into monitor and maintain. Urban-cluster portfolios show that these strategy types are unevenly distributed across China’s major urban regions (Fig. 5c). The highest-priority cities include Xiaogan, Chongqing, Tianjin, Fuzhou, Taizhou, Tianshui, Hefei, Lianyungang, Lanzhou and Shaoxing (Fig. 5e). These cities combine different mechanisms: some are coastal or port-adjacent, some are inland service hubs, and some are constrained by mountainous or corridor geography. The typology therefore avoids a one-size-fits-all adaptation message: cities with similar physical exposure may require different interventions because their functional roles differ."
    )
    add_para(
        doc,
        "Hazard dominance also varies. A slight majority of cities (56.1%) are single-hazard dominated, whereas 43.9% remain multi-hazard relevant (Fig. 5d). River flooding is the dominant hazard for 35.4% of cities, landslides for 19.6% and coastal flooding for 16.1%; 28.9% have no modeled service loss under the evaluated SSP245 single-hazard losses. The composition of dominant hazards within each priority type further shows that adaptation categories are not equivalent to hazard categories (Fig. 5f). This finding supports a differentiated adaptation strategy: some cities need hazard-specific protection, while others need broader multi-hazard service-resilience planning."
    )
    add_figure(
        doc,
        "fig5",
        "Fig. 5 | City adaptation priorities from the separation of structural and functional losses. a, City adaptation priority types across China. Taiwan is retained in the basemap and shown without city-level loss data. b, Priority matrix combining the physical asset exposure index and service-loss criticality index. c, Urban-cluster adaptation portfolios and the number of top-decile priority cities. d, Distribution of dominant-hazard shares in IL, showing single-hazard-dominated and multi-hazard-relevant cities. e, Top integrated-priority cities. Bar colour indicates the dominant hazard. f, Dominant hazard composition within each priority type. PL and SL/IL are not summed; they are used to classify adaptation needs along separate asset and service dimensions. This design distinguishes asset hardening, corridor protection and service redundancy as different city-policy responses."
    )

    add_heading(doc, "Discussion", 1)
    add_para(
        doc,
        "The potential metrics are best read as a controlled stress test rather than as probabilistic climate damages. PLP, SLP and ILP ask what the national rail system would lose if the railway assets and services associated with a city were pushed to a maximum-disruption condition. This framing is useful because it isolates a scientific question that hazard maps alone cannot answer: does the city that contains valuable railway infrastructure also create the largest service loss for the national urban system? The answer is only partly yes. The positive PLP-SLP and SLP-ILP correlations show that infrastructure, service capacity and passenger time costs are coupled, but the imperfect relationships reveal a deeper structural-functional mismatch. This mismatch is the key urban finding. Cities are not only containers of exposed assets; they are functional positions in a scheduled service system."
    )
    add_para(
        doc,
        "Most large-scale infrastructure climate-risk assessments begin from the exposure of physical assets9-12,23,24,32. This asset-risk logic is essential because it makes climate impacts financially interpretable and gives engineers a basis for hardening tracks, bridges, stations and other assets. But cities experience railways as services. A damaged asset matters not only because it must be repaired, but because it can remove trains, overload alternative corridors, lengthen journeys and redistribute disruption across the urban system. Our analysis therefore keeps the asset-risk foundation for PL and PLP, then adds the service layer needed to understand how physical damage becomes systemic railway risk."
    )
    add_para(
        doc,
        "This distinction matters because the social value of a railway segment is expressed through the services that use it. Asset replacement value and service dependence identify overlapping but not identical geographies. This extends transport-infrastructure risk analysis from exposure accounting to service consequence analysis. It also complements urban climate-risk research showing that exposure, vulnerability and adaptive capacity often diverge18-20. The rail-specific contribution is to show where this divergence is produced by scheduled intercity services: a city can have high asset exposure because it contains expensive rail structures, or high functional criticality because its disruption removes services that many other cities depend on. In this sense, the article moves from the question “which assets are damaged?” to the more urban question “which city functions fail when assets are damaged?”"
    )
    add_para(
        doc,
        "The service-flow model also clarifies why railway resilience cannot be represented by a largest-connected-component rule alone. Network studies show that local flooding, load redistribution and bottleneck evolution can generate large-scale failures in transport systems13-17. For passenger rail, the key cascade is not only whether two nodes remain connected, but whether scheduled trains can still be operated through feasible paths. The cascade is therefore a train-service problem rather than a postscript to asset damage."
    )
    add_para(
        doc,
        "Railways are more constrained than road systems. Trains operate on scheduled paths, railway classes, station sequences, line capacity and timetable-compatible travel times. A topologically connected alternative can still be operationally useless if it is too slow, incompatible with train type or already capacity constrained. The decomposition of affected train legs confirms this point: most cancellations arise from time and capacity constraints, not from pure disconnection. This means that the railway cascade is not simply a graph-theoretic artifact. It is a service-flow failure produced by the interaction between physical disruption and the limited ability of the residual railway system to carry scheduled trains. SLP and ILP therefore represent how asset damage is amplified, damped or redistributed by railway operations."
    )
    add_para(
        doc,
        "The distinction between potentials and losses is also important for interpreting the hazard results. PLP, SLP and ILP reveal maximum-damage consequences under a standardized city-initiated stress test. PL, SL and IL instead condition those consequences on independently evaluated river flooding, coastal flooding and landslides. The study does not estimate the probability that these hazards occur together; therefore, dominance should not be interpreted as a compound-risk probability. It identifies which single hazard would dominate city losses if that hazard occurred under the modeled scenario. This is a stricter and more transparent interpretation than summing three hazards as if they were one event. It also makes the adaptation logic clearer: a city may require river-flood engineering protection, coastal exposure planning, landslide monitoring, or general service redundancy depending on which conditional loss pathway dominates."
    )
    add_para(
        doc,
        "The inequality result should not be reduced to the observation that economically larger cities have higher monetary losses. Higher GDP cities tend to produce larger IL because they have denser passenger services, higher wage-based time values and stronger network centrality. That is an exposure-weighted monetary result, not a full welfare ranking. Smaller and inland cities can still be highly vulnerable because they have fewer substitutes, less redundancy and more limited fiscal capacity to recover. This distinction aligns with urban climate-risk studies that separate exposed value from vulnerability and adaptive capacity18-20. The deeper point is that service-loss inequality has at least two layers: affluent service-dense cities concentrate national time-cost losses, while less central cities may face sharper access losses when a small number of rail links fail. A Nature Cities framing should therefore treat the rail system as an urban service network that distributes mobility opportunity unevenly before any disaster occurs."
    )
    add_para(
        doc,
        "The adaptation matrix deliberately avoids adding PL, SL and IL into a single composite loss. These metrics describe different policy problems. PL points to asset hardening, SL points to service continuity and operational redundancy, and IL points to passenger time-cost exposure. Treating them as separate dimensions yields more actionable priorities than a single total-damage ranking. Critical-corridor cities need asset protection and continuity planning together. Redundancy-improvement cities need feasible alternative paths, spare capacity and timetable flexibility, even if direct physical losses are not the highest. Asset-hardening cities need engineering protection of exposed tracks, bridges and stations. Monitor-and-maintain cities still require inspection, warning and contingency protocols, but may not justify the same capital-intensive interventions. This separation is particularly important for public investment because the cities with the largest repair bill are not always the cities whose disruption produces the largest service consequence."
    )
    add_para(
        doc,
        "Several limitations shape how the findings should be used. First, the analysis focuses on passenger rail and excludes freight, supply-chain losses, accommodation costs, mode substitution and broader welfare impacts. Freight exclusion is especially important because rail corridors can be economically critical even when passenger services are limited. Second, passenger exposure is estimated from service capacity and occupancy assumptions rather than observed ticket sales, so IL should be read as a passenger time-cost proxy rather than observed welfare loss. Third, disruption duration and value-of-time assumptions strongly affect IL, which is why the sensitivity analysis is central rather than supplementary. Fourth, river flooding, coastal flooding and landslides are evaluated as independent single-hazard events; joint-event probability and compound-hazard dependence require a separate probabilistic framework. Finally, asset-cost estimates and hazard intensity functions remain uncertain. Future work should connect timetable data with observed ticketing, historical closures, operator recovery records and freight flows, allowing the stress-test potentials developed here to be validated against observed disruptions."
    )

    add_heading(doc, "Methods", 1)
    add_heading(doc, "Study units, notation and price year", 2)
    add_para(
        doc,
        "The analysis uses cities as the main reporting unit and a 1-km railway grid as the computational unit, following the city-scale framing used in recent urban systems studies20. Let i denote a city, g a 1-km grid cell, e a railway infrastructure segment, t a scheduled passenger train leg and h a hazard type. The three hazard types are river flooding, coastal flooding and landslides. The railway infrastructure network is represented as G = (V, E), where V contains stations, junctions and segment endpoints, and E contains adjacent railway segments. All monetary quantities are converted to 2025 RMB before aggregation. If a unit-cost or socioeconomic parameter is reported in year y, the 2025 value is calculated using an inflation multiplier."
    )
    add_formula(doc, "x_2025 = x_y * CPI_2025 / CPI_y")
    add_para(
        doc,
        "This price normalization is applied consistently to rail replacement costs, passenger service value, city wage-based value of time and all other monetary parameters. The notation distinguishes loss potential from hazard-conditioned loss. PLP, SLP and ILP are pre-hazard potential quantities used to compare structural and functional vulnerability under a standardized maximum-disruption stress test. For each city, the stress test assumes that the city’s relevant railway assets are damaged sufficiently to initiate the largest modeled service disruption attributable to that city. It is therefore an upper-bound scenario for identifying critical structural and functional positions, not an expected annual loss and not a hazard probability. PL, SL and IL are conditional losses under a specified hazard h."
    )
    add_para(
        doc,
        "The metrics are designed to keep asset damage and service consequences analytically separate. Probabilistic expected-annual-damage frameworks integrate event probabilities, exposed asset length, depth-damage curves and replacement costs to estimate average annual direct asset damage32. Our PL calculation uses the same risk logic of hazard, exposure, vulnerability and replacement value. SLP and ILP then add an operational service layer by evaluating how direct infrastructure failure changes train services, residual capacity and passenger time costs. Thus, PL is an asset-damage metric, whereas SLP/SL and ILP/IL are service-system consequence metrics."
    )

    add_heading(doc, "Railway infrastructure reconstruction and city assignment", 2)
    add_para(
        doc,
        "Railway infrastructure was reconstructed from OpenStreetMap/OpenRailwayMap-derived geometries and station data21. Segments were cleaned, snapped at intersections and stations, and split where they crossed 1-km grid boundaries or city boundaries. Each segment e was assigned length L_e, railway class r(e), number of tracks n_e where available, speed or train-class compatibility where available, station or bridge/tunnel indicators where available, grid cell g(e) and city i(e). Segments that crossed multiple cities were split so that each sub-segment had a unique city identifier. Taiwan is retained in the national basemap, but unmatched service and loss records are treated as missing rather than zero."
    )
    add_para(
        doc,
        "Passenger services were reconstructed from 12306 scheduled train information22, including train identifiers, origins and destinations, intermediate stops and arrival/departure times. Each train was decomposed into adjacent station-to-station legs. For each leg t, the original path p_t^0 was assigned to the infrastructure network using the least generalized travel time path constrained by station order and train-class compatibility. The scheduled service load on a segment is the sum of all assigned train legs that use that segment."
    )
    add_formula(doc, "L_e^0 = sum_t w_t * I(e in p_t^0)")
    add_para(
        doc,
        "Here L_e^0 is the baseline scheduled train-leg load on segment e, w_t is the train-leg service weight, and I(.) is an indicator function. In the baseline calculation w_t = 1 for a scheduled train leg; passenger-weighted calculations use q_t, the estimated number of passengers on leg t. City-level passenger rail service intensity combines scheduled stop frequency, station connectivity and intercity link weights, and is used only as the service baseline in Fig. 1."
    )

    add_heading(doc, "Passenger exposure and value of time", 2)
    add_para(
        doc,
        "Because realized ticket sales are not publicly available for all train services, passenger exposure is estimated as service-capacity-weighted passenger exposure rather than observed ridership. For each train leg, passenger exposure q_t is calculated from train-type seat capacity and an occupancy rate. The baseline occupancy rate is 60%, with sensitivity tests using lower and higher occupancy assumptions. Train-type capacities distinguish high-speed G/D/C services from conventional Z/T/K and ordinary passenger services."
    )
    add_formula(doc, "q_t = seats_type(t) * occ_type(t)")
    add_para(
        doc,
        "The value of travel time is city-specific. For a passenger trip affected on leg t, the monetary value of one hour is based on the 2025 wage level of the destination city, with alternative origin- and destination-based assignments tested in sensitivity analysis. If wage_i is annual labour remuneration in city i and H_work is annual working hours, then the hourly value of time is:"
    )
    add_formula(doc, "VOT_i = wage_i,2025 / H_work")
    add_para(
        doc,
        "This wage-based value of time is used as a partial passenger time-cost proxy, consistent with transport appraisal practice that values delay and travel-time savings as core economic quantities30. It does not represent all welfare loss, mode substitution cost, accommodation cost, missed connections or freight and supply-chain impacts."
    )

    add_heading(doc, "Physical asset replacement cost and PLP", 2)
    add_para(
        doc,
        "The physical asset replacement value of each segment combines line replacement cost, station assets and bridge/tunnel modifiers. Unit construction or replacement costs are assigned by railway class, track number and terrain/structure modifiers, following asset-risk approaches in transport infrastructure studies9,11,12,31, then converted to 2025 RMB. This avoids treating all railway kilometres as having the same value and allows high-speed, multi-track, bridge-rich and tunnel-rich segments to carry higher replacement costs."
    )
    add_formula(doc, "RC_e = L_e * c_r(e),2025 * m_track(e) * m_struct(e) + S_e * c_station(e),2025")
    add_para(
        doc,
        "Here RC_e is replacement cost, c_r(e),2025 is the 2025 unit replacement cost for railway class r(e), m_track(e) adjusts for the number of tracks, m_struct(e) adjusts for bridges, tunnels or elevated structures, and S_e is a station indicator or station asset weight. City-level physical loss potential is the sum of replacement values for rail assets assigned to the city under the standardized stress-test exposure set."
    )
    add_formula(doc, "PLP_i = sum_{e: i(e)=i} RC_e * z_e")
    add_para(
        doc,
        "The term z_e is a potential exposure indicator. In the maximum-potential stress test z_e = 1 for evaluated rail assets inside the initiating city, meaning that PLP reports the replacement value that would be lost under the city-level maximum-damage scenario. Under a hazard-conditioned event, z_e is replaced by the hazard-specific damage ratio rho_e,h, yielding physical loss PL rather than PLP."
    )
    add_formula(doc, "PL_i,h = sum_{e: i(e)=i} RC_e * rho_e,h")

    add_heading(doc, "Hazard-specific damage and failure ratios", 2)
    add_para(
        doc,
        "Hazard-conditioned losses are calculated by translating hazard intensity at each railway segment into a damage or failure ratio. For each hazard h, the segment-level ratio rho_e,h ranges from 0 to 1 and combines three elements: whether the railway segment is exposed to the hazard footprint, the local hazard intensity, and a vulnerability function that converts intensity into damage. This common structure keeps the three hazards comparable while allowing each hazard to retain its own physical interpretation."
    )
    add_formula(doc, "rho_e,h = exposure_e,h * vuln_h(intensity_e,h)")
    add_para(
        doc,
        "For river flooding, inundation depths are taken from CaMa-Flood25. Late-century 100-year flood depths are generated from daily runoff under the selected SSP scenario and downscaled to the railway grid. To avoid over-amplifying the river-flood signal while preserving local spatial heterogeneity, we apply a city or urban-agglomeration scaling factor alpha_i derived from Jiang et al. 2023 benchmarks27. Cities with literature-supported benchmarks use their own alpha_i. Cities without benchmarks use the mean alpha value estimated from benchmarked cities. The scaling is applied to the damage ratio, not to the spatial footprint, so the relative distribution of deeper and shallower flooded rail segments within each city is preserved."
    )
    add_formula(doc, "d_e,river = max(0, depth_e,river - depth_adapt_e)")
    add_formula(doc, "rho_e,river = min(1, alpha_i * f_depth(d_e,river))")
    add_para(
        doc,
        "The term depth_adapt_e represents the adaptation or engineering protection threshold. In the future-risk calculation, the SSP126 inundation depth is treated as a conservative fortification benchmark, so damage is counted only for the exceedance above that benchmark. The function f_depth(.) is a railway-relevant depth-damage curve bounded between 0 and 1. This produces partial damage for shallow exceedance and complete functional failure for severe inundation."
    )
    add_para(
        doc,
        "For coastal flooding, the Rogers et al. 2025 coastal flood exposure product is used as the primary inundation source28, replacing the earlier bathtub-style inundation approach. The coastal hazard surface is intersected with railway segments and converted to segment-level damage using the modelled coastal flood depth or exposure class. Where the product reports inundated depth, the same bounded depth-damage function is used; where it reports exposure class, the class is mapped to a corresponding damage interval. This design avoids assuming that all low-elevation coastal land is flooded and instead uses a hydrodynamically informed coastal exposure product."
    )
    add_formula(doc, "rho_e,coast = f_coast(depth_or_class_e,RH2025)")
    add_para(
        doc,
        "For landslides, the hazard does not have a continuous inundation depth. We therefore estimate failure likelihood from rainfall-triggered landslide susceptibility and the frequency of rainfall events exceeding empirical rainfall thresholds, informed by recent landslide hazard modelling8. Susceptibility captures terrain and geological predisposition, while exceedance frequency captures the climate-driven triggering component. The landslide damage ratio is bounded at 1 and can be interpreted as an expected disruption probability for each segment."
    )
    add_formula(doc, "rho_e,slide = min(1, S_e * F_e * beta_slide)")
    add_para(
        doc,
        "Here S_e is landslide susceptibility, F_e is the frequency of rainfall-threshold exceedance and beta_slide is a calibration coefficient that converts susceptibility-frequency products into a segment disruption ratio. Because landslides usually affect localized segments rather than broad continuous floodplains, this formulation preserves high local variability and prevents landslide losses from being smoothed across whole cities."
    )
    add_para(
        doc,
        "Each hazard is evaluated independently. The analysis does not estimate joint probability among river flooding, coastal flooding and landslides; therefore, hazard dominance in Fig. 5 should be interpreted as dominance among conditional single-hazard losses rather than as a compound-event probability. The city-level hazard exposure measures in Fig. 4 are calculated by aggregating segment-level exposure indicators, population, GDP and service intensity within each city for one hazard at a time."
    )
    add_formula(doc, "Expose_i,h = I(sum_{e in i} I(rho_e,h > 0) > 0)")
    add_formula(doc, "ServiceExpose_i,h = sum_{t: p_t^0 intersects E_i,h} w_t")
    add_para(
        doc,
        "The set E_i,h contains railway segments in city i with rho_e,h > 0. Segment-level damage ratios enter the loss model in two ways. First, they directly scale physical asset replacement cost to calculate PL. Second, they reduce residual capacity and trigger the service-flow model used to calculate SL and IL. Severe damage can remove a segment from service, while partial damage reduces its available capacity."
    )

    add_heading(doc, "Capacity-constrained service-flow model", 2)
    add_para(
        doc,
        "The service-flow model evaluates how a segment-level disruption changes scheduled passenger services. For each disrupted segment or city-initiated disruption set, the model first identifies all scheduled train legs whose original path uses a degraded or failed segment. The residual capacity of each segment is calculated by reducing its baseline capacity according to the hazard damage ratio."
    )
    add_formula(doc, "C'_e,h = C_e * (1 - rho_e,h)")
    add_para(
        doc,
        "Baseline capacity C_e is approximated from observed scheduled train frequency multiplied by a spare-capacity factor, or from track number and train-class slot assumptions where these attributes are available. This follows the logic of load-based transportation resilience analysis, where network function depends on both topology and flow allocation13-17. The parameterization is deliberately transparent: it treats current scheduled service as observed usage and adds a limited operational buffer rather than assuming unlimited rerouting capacity."
    )
    add_formula(doc, "C_e = lambda * L_e^0")
    add_para(
        doc,
        "Affected train legs are then evaluated using k-shortest feasible alternative paths. A candidate alternative path p_t^a is feasible only if it satisfies four conditions: network connectivity, train-class compatibility, travel-time tolerance and residual capacity. Travel-time tolerance is represented by gamma; in the baseline, a train leg cannot be rerouted if the alternative travel time exceeds gamma times the original travel time."
    )
    add_formula(doc, "p_t^a feasible if connected, class-compatible, T(p_t^a) <= gamma*T(p_t^0), and load_e + w_t <= C'_e,h for all e in p_t^a")
    add_para(
        doc,
        "If no connected path exists, the train leg is topologically cancelled. If a connected path exists but no path meets the time threshold, the leg is time-constrained cancelled. If the path meets connectivity and time constraints but residual capacity is insufficient after accounting for previously rerouted trains, the leg is capacity-constrained cancelled. If a feasible path is found, the train leg is rerouted and the load on all segments in the alternative path is updated. The process is iterated until no additional overload occurs or the maximum iteration count is reached."
    )
    add_formula(doc, "load'_e = load_e - removed_load_e + rerouted_load_e")
    add_para(
        doc,
        "The model therefore does not equate all links outside the largest connected component with failure. Functional loss occurs only when scheduled services cannot be accommodated by the residual network or when feasible rerouting produces delay."
    )

    add_heading(doc, "Systemic loss potential and hazard-conditioned SL", 2)
    add_para(
        doc,
        "Systemic loss is defined as the monetary value of scheduled passenger service capacity that is degraded or cannot be carried by the residual network. For each train leg, the service-loss factor sigma_t is 0 for unaffected services, 1 for cancelled services and the relative travel-time penalty for successfully rerouted services. This makes SLP a service-capacity loss metric rather than an asset-damage metric."
    )
    add_formula(doc, "sigma_t = 0 if unaffected; 1 if cancelled; (T(p_t^a)-T(p_t^0))/T(p_t^0) if rerouted")
    add_para(
        doc,
        "The passenger-kilometre value v_pkm,2025 converts lost or degraded passenger service capacity into RMB. It can be estimated from passenger rail revenue per passenger-kilometre or a fare-equivalent service value and is converted to 2025 RMB. Pre-hazard SLP for city i is calculated under the standardized maximum-disruption stress test initiated by city i. Hazard-conditioned SL replaces the stress-test disruption set with hazard-specific damaged segments and damage ratios."
    )
    add_formula(doc, "SLP_i = sum_{t affected by stress test in i} q_t * D_t * sigma_t * v_pkm,2025")
    add_formula(doc, "SL_i,h = sum_{t affected by hazard h in i} q_t * D_t * sigma_t,h * v_pkm,2025")
    add_para(
        doc,
        "Here D_t is the original service distance of train leg t. The unit is RMB because q_t is passengers, D_t is kilometres, sigma_t is dimensionless and v_pkm,2025 is RMB per passenger-kilometre. This formulation explains why SLP and SL should not be divided by 1e9 or rescaled except for display in figures."
    )

    add_heading(doc, "Infrastructure-service loss potential and hazard-conditioned IL", 2)
    add_para(
        doc,
        "Infrastructure-service loss is a passenger time-cost metric. For rerouted services, time loss is the difference between alternative and original travel time. For cancelled services, time loss is represented by a disruption duration or waiting-time proxy based on recovery-duration scenarios. The baseline uses a median recovery-duration assumption, with short and long recovery scenarios used for sensitivity analysis."
    )
    add_formula(doc, "DeltaT_t = T(p_t^a)-T(p_t^0) if rerouted; H_h if cancelled")
    add_para(
        doc,
        "ILP is then calculated as the value of passenger time lost under the standardized maximum-disruption stress test, while IL is calculated under a specified hazard h. If the train schedule is daily, N_h is the number of disrupted service days for hazard h. In potential calculations N_h is replaced by the benchmark disruption duration used in the stress test."
    )
    add_formula(doc, "ILP_i = sum_{t affected by stress test in i} q_t * VOT_dest(t),2025 * DeltaT_t")
    add_formula(doc, "IL_i,h = sum_{t affected by hazard h in i} q_t * VOT_dest(t),2025 * DeltaT_t,h * N_h")
    add_para(
        doc,
        "The unit is RMB because q_t is passengers, VOT is RMB per passenger-hour, DeltaT_t is hours and N_h is days when daily train schedules are accumulated over a disruption duration. IL and ILP are therefore passenger time-loss proxies. They exclude freight, supply-chain losses, mode substitution costs, ticket refunds, accommodation costs and broader welfare impacts."
    )

    add_heading(doc, "City aggregation, concentration and adaptation priority", 2)
    add_para(
        doc,
        "Segment- and train-leg-level losses are aggregated to cities by the initiating city of the disrupted infrastructure for PL and by the affected service assignment for SL and IL. National contribution shares are calculated by dividing each city’s loss by the national total for the same metric. Top-city concentration is reported for the top 10 and top 30 cities. Correlations use log10-transformed city losses to reduce the influence of extreme values while retaining differences across the upper tail."
    )
    add_formula(doc, "share_i,m = loss_i,m / sum_i loss_i,m")
    add_para(
        doc,
        "Adaptation priority is defined using two separate indices rather than by summing PL, SL and IL. The physical asset exposure index is the percentile rank of log-transformed maximum PL across the three independent hazards. The service-loss criticality index is the average of percentile-ranked maximum SL and maximum IL. Cities are then classified into four adaptation types using high-exposure and high-criticality thresholds."
    )
    add_formula(doc, "AssetIndex_i = percentile(log(1 + max_h PL_i,h))")
    add_formula(doc, "ServiceIndex_i = 0.5*percentile(log(1 + max_h SL_i,h)) + 0.5*percentile(log(1 + max_h IL_i,h))")
    add_para(
        doc,
        "Cities with high AssetIndex and high ServiceIndex are classified as protect critical corridors. Cities with low AssetIndex and high ServiceIndex are classified as improve redundancy. Cities with high AssetIndex and low ServiceIndex are classified as harden exposed assets. The remaining cities are classified as monitor and maintain. This classification is designed to preserve the conceptual distinction between structural asset exposure and functional service criticality."
    )

    add_heading(doc, "Uncertainty and sensitivity analysis", 2)
    add_para(
        doc,
        "Uncertainty is evaluated through parameter sensitivity rather than hidden calibration. The main sensitivity dimensions are occupancy rate, spare-capacity factor lambda, travel-time tolerance gamma, value of time, recovery duration and hazard damage functions. SLP is expected to be most sensitive to capacity and rerouting parameters, whereas IL is additionally sensitive to value of time and disruption duration. This separation is used in Fig. 3 to show why functional service loss and passenger time-cost loss respond differently to modelling assumptions. The approach follows the reporting logic of recent Nature Cities articles: methods should expose model choices, sensitivity and classification rules rather than only reporting final maps."
    )

    add_heading(doc, "References", 1)
    references = [
        "International Energy Agency. The Future of Rail: Opportunities for Energy and the Environment. International Energy Agency (2019).",
        "Ministry of Transport of the People’s Republic of China. Transportation Industry Development Statistical Bulletin at 2022. https://www.gov.cn/govweb/lianbo/bumen/202306/content_6887539.htm (2023).",
        "Melvin, A. M. et al. Climate change damages to Alaska public infrastructure and the economics of proactive adaptation. Proc. Natl Acad. Sci. USA 114, E122-E131 (2017).",
        "Dottori, F. et al. Increased human and economic losses from river flooding with anthropogenic warming. Nat. Clim. Chang. 8, 781-786 (2018).",
        "Hirabayashi, Y. et al. Global flood risk under climate change. Nat. Clim. Chang. 3, 816-821 (2013).",
        "Izaguirre, C., Losada, I. J., Camus, P., Vigh, J. L. & Stenek, V. Climate change risk to global port operations. Nat. Clim. Chang. 11, 14-20 (2021).",
        "Mondini, A. C., Guzzetti, F. & Melillo, M. Deep learning forecast of rainfall-induced shallow landslides. Nat. Commun. 14, 2466 (2023).",
        "Emberson, R., Kirschbaum, D. & Stanley, T. Global connections between El Nino and landslide impacts. Nat. Commun. 12, 2262 (2021).",
        "Koks, E. E. et al. A global multi-hazard risk analysis of road and railway infrastructure assets. Nat. Commun. 10, 2677 (2019).",
        "Debortoli, N. S., Clark, D. G., Ford, J. D., Sayles, J. S. & Diaconescu, E. P. An integrative climate change vulnerability index for Arctic aviation and marine transportation. Nat. Commun. 10, 2596 (2019).",
        "Liu, K., Wang, Q., Wang, M. & Koks, E. E. Global transportation infrastructure exposure to the change of precipitation in a warmer world. Nat. Commun. 14, 2541 (2023).",
        "Palin, E. J., Stipanovic Oslakovic, I., Gavin, K. & Quinn, A. Implications of climate change for railway infrastructure. Wiley Interdiscip. Rev. Clim. Chang. 12, e728 (2021).",
        "Wang, W., Yang, S., Stanley, H. E. & Gao, J. Local floods induce large-scale abrupt failures of road networks. Nat. Commun. 10, 2114 (2019).",
        "Li, D. et al. Percolation transition in dynamical traffic network with evolving critical bottlenecks. Proc. Natl Acad. Sci. USA 112, 669-672 (2015).",
        "Ganin, A. A. et al. Resilience and efficiency in transportation networks. Sci. Adv. 3, e1701079 (2017).",
        "Hamedmoghadam, H., Jalili, M., Vu, H. L. & Stone, L. Percolation of heterogeneous flows uncovers the bottlenecks of infrastructure networks. Nat. Commun. 12, 1254 (2021).",
        "Colon, C., Hallegatte, S. & Rozenberg, J. Criticality analysis of a country’s transport network via an agent-based supply chain model. Nat. Sustain. 4, 209-215 (2021).",
        "Sanders, B. F. et al. Large and inequitable flood risks in Los Angeles, California. Nat. Sustain. 6, 47-57 (2023).",
        "Ren, X. et al. Impact of high-speed rail on social equity in China: evidence from a mode choice survey. Transp. Res. Part A Policy Pract. 138, 422-441 (2020).",
        "Shan, Y. et al. City-level climate change mitigation in China. Sci. Adv. 4, eaaq0390 (2018).",
        "Ramm, F. OpenStreetMap Data in Layered GIS Format. Geofabrik GmbH (2022).",
        "China Railway. China Railway 12306. https://www.12306.cn/ (2024).",
        "Devitt, L., Neal, J., Coxon, G., Savage, J. & Wagener, T. Flood hazard potential reveals global floodplain settlement patterns. Nat. Commun. 14, 2801 (2023).",
        "Ohenhen, L. O., Shirzaei, M., Ojha, C., Sherpa, S. F. & Nicholls, R. J. Disappearing cities on US coasts. Nature 627, 108-115 (2024).",
        "Yamazaki, D., Kanae, S., Kim, H. & Oki, T. A physically based description of floodplain inundation dynamics in a global river routing model. Water Resour. Res. 47, W04501 (2011).",
        "Muis, S., Verlaan, M., Winsemius, H. C., Aerts, J. C. J. H. & Ward, P. J. A global reanalysis of storm surges and extreme sea levels. Nat. Commun. 7, 11969 (2016).",
        "Jiang, R. et al. Substantial increase in future fluvial flood risk projected in China’s major urban agglomerations. Commun. Earth Environ. 4, 389 (2023).",
        "Rogers, J. S., Maneta, M. P., Sain, S. R., Madaus, L. E. & Hacker, J. P. The role of climate and population change in global flood exposure and vulnerability. Nat. Commun. 16, 1287 (2025).",
        "O’Neill, B. C. et al. The Scenario Model Intercomparison Project (ScenarioMIP) for CMIP6. Geosci. Model Dev. 9, 3461-3482 (2016).",
        "U.S. Department of Transportation. Departmental Guidance on Valuation of Travel Time in Economic Analysis. U.S. Department of Transportation (2024).",
        "Huizinga, J., de Moel, H. & Szewczyk, W. Global Flood Depth-Damage Functions: Methodology and the Database with Guidelines. Publications Office of the European Union (2017).",
        "Nawarat, K. et al. Coastal flood risk to European surface transport infrastructure at different global warming levels. Nat. Clim. Chang. 16, 172-178 (2026).",
    ]
    for idx, ref in enumerate(references, 1):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.25)
        p.paragraph_format.first_line_indent = Inches(-0.25)
        p.paragraph_format.space_after = Pt(3)
        run = p.add_run(f"{idx}. {ref}")
        set_run_font(run, size=9)

    add_heading(doc, "Data availability", 1)
    add_para(
        doc,
        "The datasets used in this study are sourced from publicly available repositories. Train operation plan data for the railway system were collected from the Chinese online train booking system (http://www.12306.cn). Railway geometries and station locations were derived from OpenStreetMap/OpenRailwayMap data. DEM data at 3 arc-second resolution were obtained from HydroSHEDS Core Data (https://www.hydrosheds.org/hydrosheds-core-downloads). Historical GDP data were sourced from gridded datasets for population and economy (https://www.scidb.cn/en/detail?dataSetId=73c1ddbd79e54638bd0ca2a6bd48e3ff). GDP projections for the late twenty-first century were extracted from the global dataset of gridded population and GDP scenarios (http://www.cger.nies.go.jp/gcp/population-and-gdp.html). Daily runoff data were derived from the World Climate Research Programme CMIP6 database (https://esgf-node.llnl.gov/search/cmip6/). Input data for generating coastal flooding scenarios are available from https://zenodo.org/records/6969115. The dataset for landslides under climate change can be accessed at https://doi.org/10.6084/m9.figshare.23694501.v1. All other data necessary to support the study’s conclusions are presented in the paper."
    )
    add_heading(doc, "Code availability", 1)
    add_para(
        doc,
        "The analysis and figure-generation code for the five main figures has been organized into a GitHub-ready project titled china-railway-systemic-risk. The repository includes documented scripts for railway service reconstruction, PLP/SLP/ILP calculation, hazard-conditioned loss analysis and generation of Figs. 1-5. The repository URL should be inserted here after public release."
    )

    apply_superscript_citations(doc)

    out = OUT / "rewritten_manuscript_nature_cities_draft.docx"
    doc.save(out)
    return out


if __name__ == "__main__":
    print(build_doc())
