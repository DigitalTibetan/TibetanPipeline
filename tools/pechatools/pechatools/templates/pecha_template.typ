// Tibetan Pecha (Oblong Traditional Leaf) Template for Typst
// Part of the Tertön Sogyal Lerab Lingpa Decipherment & Corpus Engine
// Implements Authentic 19th-Century Nyag-rong Woodblock Layout Rules (TBRC W21810)

#let bsdus_ming_state = state("bsdus_ming", "")

#let tib_digits = ("༠", "༡", "༢", "༣", "༤", "༥", "༦", "༧", "༨", "༩")
#let to_tib(n) = {
  let s = str(n)
  let out = ""
  for i in range(s.len()) {
    let d = int(s.at(i))
    out += tib_digits.at(d)
  }
  out
}

#let pecha_edition(
  volume_letter: "ཀ",
  volume_title: "Volume 01 - Ka",
  body
) = {
  set page(
    width: 380mm,
    height: 105mm,
    margin: (left: 48mm, right: 40mm, top: 18mm, bottom: 18mm),
    fill: rgb("#fffdf7"),
    background: context {
      let p_global = counter(page).get().first()
      
      // Calculate text-relative page number
      let start_matches = query(selector(<text_start_marker>)).filter(m => m.location().page() <= p_global)
      let text_start_page = if start_matches.len() > 0 { start_matches.last().location().page() } else { 1 }
      let p_text = p_global - text_start_page + 1
      
      let leaf = calc.div-euclid(p_text, 2) + 1
      let side = if calc.odd(p_text) { "གཡོན" } else { "གཡས" }
      
      // Determine authentic bsdus_ming from metadata markers
      let matches = query(selector(<bsdus_marker>)).filter(m => m.location().page() <= p_global)
      let margin_label = if matches.len() > 0 and matches.last().value != "" { matches.last().value } else { "ལས་གླིང་།" }
      
      // Check if current page is an introductory or title leaf
      let intro_matches = query(selector(<intro_page_marker>)).filter(m => m.location().page() == p_global)
      let is_intro = intro_matches.len() > 0
      
      // 1. Outer vermilion border
      place(top + left, dx: 8mm, dy: 8mm,
        rect(width: 364mm, height: 89mm, stroke: 1.5pt + rgb("#8b1e0f"))
      )
      // 2. Inner fine vermilion rule
      place(top + left, dx: 9.5mm, dy: 9.5mm,
        rect(width: 361mm, height: 86mm, stroke: 0.5pt + rgb("#8b1e0f"))
      )
      // 3. Left margin divider line (yig mgo)
      place(top + left, dx: 42mm, dy: 9.5mm,
        line(start: (0mm, 0mm), end: (0mm, 86mm), stroke: 0.6pt + rgb("#8b1e0f"))
      )
      // 4. Right margin divider line
      place(top + left, dx: 344mm, dy: 9.5mm,
        line(start: (0mm, 0mm), end: (0mm, 86mm), stroke: 0.6pt + rgb("#8b1e0f"))
      )
      
      // 5. Left margin rotated text (90 / 270 deg) along the vertical spine
      place(top + left, dx: 14mm, dy: 52.5mm,
        rotate(-90deg)[
          #text(font: "Noto Serif Tibetan", size: 9.5pt, weight: "bold", fill: rgb("#8b1e0f"))[
            #if side == "གཡོན" [
              #volume_letter · #margin_label · #to_tib(leaf) གཡོན
            ] else [
              #margin_label · #to_tib(leaf) གཡས
            ]
          ]
        ]
      )
      
      // 6. Right margin rotated text (volume & cumulative page)
      place(top + left, dx: 345mm, dy: 52.5mm,
        rotate(90deg)[
          #text(font: "Noto Serif Tibetan", size: 8.5pt, fill: rgb("#777777"))[
            #volume_letter · #to_tib(p_global)
          ]
        ]
      )
      
      // 7. Flanking lineage master compartments (for title and intro leaves)
      if is_intro {
        // Left lineage compartment
        place(top + left, dx: 44.5mm, dy: 12mm,
          rect(width: 38mm, height: 81mm, stroke: 0.8pt + rgb("#8b1e0f"), radius: 1pt)[
            #align(center + horizon)[
              #text(font: "Noto Serif Tibetan", size: 8.5pt, fill: rgb("#aa4433"))[
                ༄༅། །སྐུ་བརྙན།
              ]
            ]
          ]
        )
        // Right lineage compartment
        place(top + left, dx: 303.5mm, dy: 12mm,
          rect(width: 38mm, height: 81mm, stroke: 0.8pt + rgb("#8b1e0f"), radius: 1pt)[
            #align(center + horizon)[
              #text(font: "Noto Serif Tibetan", size: 8.5pt, fill: rgb("#aa4433"))[
                ༄༅། །སྐུ་བརྙན།
              ]
            ]
          ]
        )
        // Central text box double border
        place(top + left, dx: 84.5mm, dy: 12mm,
          rect(width: 217mm, height: 81mm, stroke: 0.8pt + rgb("#8b1e0f"), radius: 1pt)
        )
      }
    }
  )

  // Standard leaf text settings: calibrated strictly for 6 lines per leaf
  set text(font: ("Noto Serif Tibetan", "Dakini Script"), size: 15pt, lang: "bo")
  set par(justify: true, leading: 24pt, spacing: 24pt, first-line-indent: 0pt)
  
  body
}

#let dakini(body) = text(font: "Dakini Script", size: 26pt, fill: rgb("#8b1e0f"), body)

// Title Leaf (Leaf 1b): 1 prominent centered line inside framed central box
#let pecha_title_leaf(
  dakini_code: none,
  dakini_text: "",
  image_path: none,
  title_text: "",
  bsdus_ming: ""
) = {
  page(margin: (left: 88mm, right: 80mm, top: 22mm, bottom: 20mm))[
    #metadata(true)<text_start_marker>
    #if bsdus_ming != "" [
      #metadata(bsdus_ming)<bsdus_marker>
    ]
    #metadata(true)<intro_page_marker>
    #v(12pt)
    #align(center)[
      #if dakini_text != "" [
        #dakini(dakini_text)
        #v(6pt)
      ] else if dakini_code != none [
        #dakini(dakini_code)
        #v(6pt)
      ] else if image_path != none [
        #image(image_path, height: 24pt)
        #v(6pt)
      ]
      #text(weight: "bold", size: 16pt, fill: rgb("#111111"))[
        #if not title_text.starts-with("༄") [༄༅༅། །] #title_text
      ]
    ]
  ]
}

// Introductory Leaf 2a: 4 lines inside central framed box
#let pecha_intro_leaf_4(content, bsdus_ming: "") = {
  page(margin: (left: 88mm, right: 80mm, top: 16mm, bottom: 16mm))[
    #if bsdus_ming != "" [
      #metadata(bsdus_ming)<bsdus_marker>
    ]
    #metadata(true)<intro_page_marker>
    #set text(size: 14pt)
    #set par(leading: 16.5pt)
    #content
  ]
}

// Introductory Leaf 2b: 5 lines inside central framed box
#let pecha_intro_leaf_5(content, bsdus_ming: "") = {
  page(margin: (left: 88mm, right: 80mm, top: 15mm, bottom: 15mm))[
    #if bsdus_ming != "" [
      #metadata(bsdus_ming)<bsdus_marker>
    ]
    #metadata(true)<intro_page_marker>
    #set text(size: 13.5pt)
    #set par(leading: 13.5pt)
    #content
  ]
}

// Inline heading fallback
#let pecha_heading(dakini_code: none, dakini_text: "", image_path: none, title_text: "", bsdus_ming: "") = {
  if bsdus_ming != "" [
    #metadata(bsdus_ming)<bsdus_marker>
  ]
  align(center)[
    #if dakini_text != "" [
      #v(2pt)
      #dakini(dakini_text)
      #v(2pt)
    ] else if dakini_code != none [
      #v(2pt)
      #dakini(dakini_code)
      #v(2pt)
    ] else if image_path != none [
      #v(2pt)
      #image(image_path, height: 22pt)
      #v(2pt)
    ]
    #text(weight: "bold", size: 15pt, fill: rgb("#111111"))[
      #if not title_text.starts-with("༄") [༄༅༅། །] #title_text
    ]
    #v(4pt)
  ]
}
