type Props = {
    title: string;
    desc: string;
  };
  
  export function EmptyPage({ title, desc }: Props) {
    return (
      <div className="page-wrap">
        <h1 className="page-title">{title}</h1>
        <p className="page-desc">{desc}</p>
      </div>
    );
  }