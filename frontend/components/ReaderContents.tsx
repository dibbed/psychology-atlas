type ReaderLink = { id: string; label: string };
export default function ReaderContents({ sections }: { sections: ReaderLink[] }) {
  if (!sections.length) return null;
  return <nav className="reader-contents" aria-label="فهرست مطالب">
    <strong>در این صفحه</strong>
    <ul>{sections.map(({ id, label }) => <li key={id}><a href={"#" + id}>{label}</a></li>)}</ul>
  </nav>;
}
