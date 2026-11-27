"""Recover the exact embedded figures from the supplied 10-page manuscript PDF.

The original standalone figure files were not present in the local copy.  This
script extracts the image and vector Form XObjects already embedded in the PDF,
without redrawing or changing their scientific content.
"""

from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
import pypdfium2 as pdfium


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "ROH_2026_Ioannidou_Kakosimos_120.pdf"
FIGURES = ROOT / "figures"


def extract_form(reader: PdfReader, page_index: int, form_name: str, output: str) -> None:
    source_page = reader.pages[page_index]
    form = source_page["/Resources"]["/XObject"][form_name].get_object()
    x0, y0, x1, y1 = map(float, form["/BBox"])
    writer = PdfWriter()
    page = writer.add_blank_page(width=x1 - x0, height=y1 - y0)
    cloned_form = form.clone(writer)
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/XObject"): DictionaryObject({NameObject("/Figure"): cloned_form})}
    )
    stream = DecodedStreamObject()
    stream.set_data(f"q 1 0 0 1 {-x0} {-y0} cm /Figure Do Q\n".encode("ascii"))
    page[NameObject("/Contents")] = writer._add_object(stream)
    with (FIGURES / output).open("wb") as handle:
        writer.write(handle)


def main() -> None:
    FIGURES.mkdir(exist_ok=True)
    reader = PdfReader(SOURCE)
    setup = next(image for image in reader.pages[2].images if image.name == "Im0.png")
    (FIGURES / "experimental_setup.png").write_bytes(setup.data)
    for page_index, form_name, output in [
        (3, "/Fm1", "geometry_mass_constrained.pdf"),
        (5, "/Fm2", "initial_geometry_120.pdf"),
        (6, "/Fm3", "model_comparison_120.pdf"),
        (7, "/Fm4", "Fig5_120.pdf"),
    ]:
        extract_form(reader, page_index, form_name, output)
        print(output)
    # Raster counterparts permit a reliable XeLaTeX build with MiKTeX's
    # xdvipdfmx driver, which rejects the standalone recovered Form PDFs.
    pdf = pdfium.PdfDocument(SOURCE)
    crops_at_2x = [
        (3, (195, 155, 1005, 475), "geometry_mass_constrained.png"),
        (5, (225, 430, 965, 705), "initial_geometry_120.png"),
        (6, (200, 500, 1000, 846), "model_comparison_120.png"),
        (7, (210, 155, 1020, 455), "Fig5_120.png"),
    ]
    for page_index, box, output in crops_at_2x:
        image = pdf[page_index].render(scale=4).to_pil()
        image.crop(tuple(round(value * 2) for value in box)).save(FIGURES / output)
        print(output)
    print("experimental_setup.png")


if __name__ == "__main__":
    main()
