// Tibetan Modern Book / Tablet Reading Template for Typst
// Part of the Tertön Sogyal Lerab Lingpa Decipherment & Corpus Engine

#let bsdus_ming_state = state("bsdus_ming", "")

#let book_edition(
  volume_letter: "ཀ",
  volume_title: "Volume 01 - Ka",
  body
) = {
  set page(
    paper: "a4",
    margin: (inside: 25mm, outside: 22mm, top: 25mm, bottom: 25mm),
    fill: rgb("#fffdfa"),
    header: context {
      let p = counter(page).get().first()
      if p > 1 {
        let matches = query(selector(<bsdus_marker>)).filter(m => m.location().page() <= p)
        let bsdus_suffix = if matches.len() > 0 and matches.last().value != "" [ · #matches.last().value] else []
        let align_side = if calc.odd(p) { right } else { left }
        align(align_side)[
          #text(font: "Noto Serif Tibetan", size: 9pt, fill: rgb("#666666"))[
            གཏེར་ཆེན་ལས་རབ་གླིང་པའི་གསུང་འབུམ། · པོད་ #volume_letter #bsdus_suffix
          ]
          #v(-4pt)
          #line(length: 100%, stroke: 0.4pt + rgb("#cccccc"))
        ]
      }
    },
    footer: context {
      let p = counter(page).get().first()
      if p > 1 {
        let tib_digits = ("༠", "༡", "༢", "༣", "༤", "༥", "༦", "༧", "༨", "༩")
        let to_tib(n) = {
          let s = str(n)
          let out = ""
          for i in range(s.len()) {
            let d = int(s.at(i))
            out += tib_digits.at(d)
          }
          out
        }
        align(center)[
          #text(font: "Noto Serif Tibetan", size: 10pt, fill: rgb("#444444"))[
            - #to_tib(p) -
          ]
        ]
      }
    }
  )

  set text(font: ("Noto Serif Tibetan", "Dakini Script"), size: 12pt, lang: "bo")
  set par(justify: true, leading: 10pt, first-line-indent: 1.5em)

  body
}

#let dakini(body) = text(font: "Dakini Script", size: 24pt, fill: rgb("#8b1e0f"), body)

#let book_heading(dakini_code: none, dakini_text: "", image_path: none, title_text: "", text_id: "", bsdus_ming: "") = {
  if bsdus_ming != "" [
    #metadata(bsdus_ming)<bsdus_marker>
  ]
  v(14pt)
  align(center)[
    #if text_id != "" [
      #text(font: "Noto Serif", size: 9pt, fill: rgb("#888888"), weight: "bold")[Text #text_id]
      #v(2pt)
    ]
    #if dakini_text != "" [
      #dakini(dakini_text)
      #v(2pt)
    ] else if dakini_code != none [
      #dakini(dakini_code)
      #v(2pt)
    ] else if image_path != none [
      #v(2pt)
      #image(image_path, height: 20pt)
      #v(2pt)
    ]
    #text(weight: "bold", size: 14pt, fill: rgb("#8b1e0f"))[
      #if not title_text.starts-with("༄") [༄༅༅། །] #title_text
    ]
  ]
  v(8pt)
}
