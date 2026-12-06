// Local Magpie Agent adapter: one connection, models selected inside MEFinder.
export const agent = {
  id: "mefinder", name: "MEFinder",
  dir: "~/Library/Application Support/MEFinder",
  config: "~/.config/mefinder/magpie-agent.json",
  ua: ["mefinder"]
};
export function connect({gateway, models}) {
  return {
    base_url: gateway.v1,
    api_key: gateway.key,
    models: models.map(model => ({id: model.id, images: Boolean(model.images)}))
  };
}
