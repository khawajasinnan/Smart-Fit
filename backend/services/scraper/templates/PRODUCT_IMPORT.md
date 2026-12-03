# Importing products from a CSV file

Use `product_import_template.csv` in this folder. Delete its example row, keep the header row, and add one row per product.

**Two ways to import:**
- **Admin panel:** call `POST /admin/catalog/import-products` with `{"csv_text": "...", "dry_run": true}` first, then with `false`.
- **This PC:** run the script. `--dry-run` checks every row and stores nothing.
  ```
  cd D:\Smart-Fit\backend
  .venv-cpu\Scripts\python scripts\import_products_csv.py my_products.csv --dry-run
  .venv-cpu\Scripts\python scripts\import_products_csv.py my_products.csv
  ```

Every row is checked. Valid rows are stored; each invalid row is listed with its row number and the reasons. Nothing is ever made up: no price, size, stock or link.

## Columns

| Column | Required | Rules |
|---|---|---|
| product_name | yes | The store's own product name. |
| brand | yes | A store already in the catalog (e.g. `Lulusar`, `Outfitters`) or a new store's name. |
| category | yes | The store's category, e.g. `tops`, `pret`, `jeans`. |
| subcategory | no | The garment type, e.g. `crop top`, `gharara`, `kurti`, `skirt`. If empty, it's read from the name. |
| gender | yes | `men`, `women` or `unisex` (`male`, `female`, `ladies` are accepted too). |
| clothing_type | no | e.g. `western`, `eastern`. Used like `subcategory` when that's empty. |
| garment_slot | no | Where try-on puts it: `upper`, `lower`, `dress` or `none` (unstitched fabric, accessories). If empty, it comes from the garment type. |
| price | yes | PKR, above 0. `Rs 3,490` is fine. |
| discounted_price | no | PKR; not higher than `price`. If given, it's the price shown. |
| sizes | no | Separated by `\|` or `,`, e.g. `XS\|S\|M\|L`. |
| colors | no | Separated by `\|` or `,`. |
| fabric | no | Checked, not stored yet (the catalog has no column for it). |
| occasion | no | Checked, not stored yet (the catalog has no column for it). |
| image_url | yes | An `https` link ending in `.jpg`, `.jpeg`, `.png` or `.webp` (Shopify CDN links are fine). |
| product_url | yes | That product's own `https` page: `…/products/<name>`, `…/product/<name>`, `…/p/<id>` or `<name>.html`. Never a home, collection or search page. |
| availability | no | `in stock` (default), `out of stock`, or the sizes in stock, e.g. `S\|M`. |
| source | no | Where the data came from (e.g. the store's site); for your records. |

## Checks

- **Store links:** a store already in the catalog must link to its own site. A new store gets a key from its name, and all its rows must link to one site.
- **Duplicates:** a product listed twice in the file is a duplicate; the first row wins. A product already in the catalog is updated, not added twice.
- **Garment type:** the category is normalised to SmartFit's garment types (crop top, tank top, gharara, shalwar kameez, …). This is what chat search and try-on use.
- **Summary:** you get rows read, valid, new, updated, invalid rows with reasons, duplicates, and how many rows left each optional column empty.

## Where to get the data

Use the store's own product feed or pages, or a file the store gives you. Respect each site's terms and robots.txt, and don't copy from marketplaces or price-comparison sites.
