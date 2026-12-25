# One File, Whole Office

You're the cloud engineer at Teacup Dental, a group of dentist offices.

## First, keep your email private

Do this first. Then make your copy.

Open https://github.com/settings/emails, and switch on **Keep my email addresses private**. If it's on already, leave it on.

Your copy is public. GitHub puts your email address on it the moment you click Create repository. If the setting is off at that moment, anybody can read your address, and switching it on afterwards doesn't take it away.

Did you make your copy with the setting off? Switch it on, delete that copy (its Settings page, at the very bottom), and make a new one.

## Open the Desk

Do this in your codespace.

1. If a box asks whether you trust the authors of the files, click **Trust Folder & Continue**. This is your own copy of our project, and the terminal waits for that click.
2. At the bottom, click the **Ports** tab.
3. Find the row that says **The Desk** or **8080**. Point at its address, and click the globe. Leave it private: don't click Make Public.

Then click the **Terminal** tab, so you can type.

## The files

- `office.tf` builds the computers for every office.
- `flower-shop/shop.tf` is the small one you start with.
- `never-delete.txt` is a list you fill in at the end.
- The Desk is a page that shows your offices live.

If something in your practice cloud looks broken, click **Rebuild** on the Desk, then click it again. It builds everything again from the last files you applied.

When you come back after a break, the Desk says **Rebuilding** for about three minutes. Then everything is back.

The practice cloud runs inside your codespace. It's a free copy of Amazon's cloud, so nothing here costs money.
