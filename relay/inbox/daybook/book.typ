// Daybook: draws the pages that layout.js describes (book.json), at the
// Paper Pro's own size, 1620 x 2160 px at 229 ppi. Every coordinate is in px.
#let book = json(sys.inputs.at("data", default: "book.json"))
#let px(v) = v * 1pt * 72 / 229
#set page(width: px(1620), height: px(2160), margin: 0pt, fill: white)
#set text(font: "EB Garamond", top-edge: "ascender", bottom-edge: "descender", fill: black, hyphenate: false)

#let col(c) = if c == none { black } else { rgb(c) }

#let draw-text(o) = {
  let body = text(
    size: px(o.s),
    weight: if o.at("wt", default: none) == none { 400 } else { o.wt },
    style: if o.at("it", default: false) == true { "italic" } else { "normal" },
    tracking: px(o.at("tr", default: 0)),
    fill: col(o.at("c", default: none)),
    o.t,
  )
  let al = o.at("al", default: "left")
  let w = o.at("w", default: none)
  let h = o.at("h", default: none)
  if w != none {
    body = box(width: px(w), height: if h == none { auto } else { px(h) }, clip: h != none,
      align(if al == "right" { right } else if al == "center" { center } else { left }, body))
  }
  let target = o.at("link", default: none)
  if target != none { body = link(label(target), body) }
  place(top + left, dx: px(o.x), dy: px(o.y), body)
}

#let draw(o) = {
  if o.k == "t" { draw-text(o) }
  else if o.k == "l" {
    place(top + left, dx: px(o.x), dy: px(o.y), line(length: px(o.w),
      stroke: (paint: rgb(o.c), thickness: px(o.sw), dash: if o.at("dash", default: false) == true { "dotted" } else { none })))
  }
  else if o.k == "v" {
    place(top + left, dx: px(o.x), dy: px(o.y), line(angle: 90deg, length: px(o.h), stroke: px(o.sw) + rgb(o.c)))
  }
  else if o.k == "r" {
    let st = o.at("st", default: none)
    let lw = o.at("lw", default: 0)
    place(top + left, dx: px(o.x), dy: px(o.y), rect(width: px(o.w), height: px(o.h),
      fill: rgb(o.fill), radius: px(o.at("rad", default: 0)),
      stroke: if st == none { none } else { px(o.sw) + rgb(st) }))
    if lw > 0 {
      place(top + left, dx: px(o.x), dy: px(o.y), rect(width: px(lw), height: px(o.h), fill: rgb(o.lc), stroke: none))
    }
  }
  else if o.k == "o" {
    place(top + left, dx: px(o.x), dy: px(o.y), circle(radius: px(o.d / 2), stroke: px(o.sw) + rgb(o.c)))
  }
  else if o.k == "img" {
    place(top + left, dx: px(o.x), dy: px(o.y), box(width: px(o.w), height: px(o.h),
      align(center + bottom, image("plates/" + o.src, width: px(o.w), height: px(o.h), fit: "contain"))))
  }
  else if o.k == "vt" {
    place(top + left, dx: px(o.x), dy: px(o.y), box(width: px(o.w), height: px(o.h), clip: true,
      align(center + top, rotate(90deg, reflow: true,
        text(size: px(o.s), weight: o.at("wt", default: 600), tracking: px(o.at("tr", default: 0)), o.t)))))
  }
  else if o.k == "ink" {
    // handwriting from the tablet, as a polyline (archive only)
    let p = o.p
    let a = o.at("a", default: 1)
    let paint = if a < 1 { rgb(o.c).transparentize((1 - a) * 100%) } else { rgb(o.c) }
    place(top + left, curve(
      stroke: (paint: paint, thickness: px(o.w), cap: "round", join: "round"),
      curve.move((px(p.at(0)), px(p.at(1)))),
      ..range(1, int(p.len() / 2)).map(i => curve.line((px(p.at(2 * i)), px(p.at(2 * i + 1))))),
    ))
  }
  else if o.k == "lab" {
    [#metadata(none) #label(o.name)]
  }
}

#for (i, pg) in book.pages.enumerate() {
  if i > 0 { pagebreak() }
  for o in pg { draw(o) }
}
