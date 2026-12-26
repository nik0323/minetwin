import { redirect } from "next/navigation";

// La portada llega en la 9.2; mientras tanto, la única página es la de economía.
export default function Home() {
  redirect("/economia");
}
