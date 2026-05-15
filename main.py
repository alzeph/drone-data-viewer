import pandas as pd
import folium
from folium.plugins import HeatMap, MarkerCluster, MiniMap, Fullscreen
import os
import glob
from datetime import datetime
from typing import Literal
import logging
from yattag import Doc

logger = logging.getLogger(__name__)

MCC_CI = "612"  # Cote d'Ivoire


class HeatMapGenerator:

    NETWORKS = {
        '3G': {'filter': ['UMTS', 'WCDMA'], 'output': 'heatmap_3G.html'},
        '4G': {'filter': ['LTE'],            'output': 'heatmap_4G.html'},
        '5G': {'filter': ['NR'],             'output': 'heatmap_5G.html'},
    }


    RSRP_SCALE = {
        "Excellent" : [-74, 0] ,
        "Moyen" : [-84, -74],
        "Faible" : [-102, -84],
        "Tres Faible" : [-130, -102],
    }

    RSRP_COLOR_SCALE = {
        "Excellent" : "#028139",
        "Moyen": '#92D051',
        "Faible" : '#FFFF00',
        "Tres Faible": '#FF0000',
    }

    RSRP_SCALE_PERCENT = {
        1.0 : RSRP_COLOR_SCALE['Excellent'],
        0.66 : RSRP_COLOR_SCALE['Moyen'],
        0.33 : RSRP_COLOR_SCALE['Faible'],
        0.25 : RSRP_COLOR_SCALE['Tres Faible'],
    }
    
    def __init__(self, 
        network:Literal['3G', '4G', '5G'],  
        data_path="data/netscan_*.csv", 
        output_name="heatmap.html", 
        title=None
    ):
        self.input_files = glob.glob(data_path)
        self.network = network
        self.title = title
        self.output_name = output_name
        self.data = self._get_data_network()
        
    def _get_data(self) -> pd.DataFrame:
        all_dfs = []
        for file in self.input_files:
            if os.path.exists(file) and os.path.getsize(file) > 0:
                try:
                    temp_df = pd.read_csv(file, dtype={'mccmnc': str})
                    all_dfs.append(temp_df)
                except Exception as e:
                    logger.error("Erreur lecture %s : %s", file, e)

       
        if not all_dfs:
            df = pd.DataFrame(columns=['lat', 'lon', 'rsrp_dbm', 'rat', 'mccmnc'])
        else:
            df = pd.concat(all_dfs, ignore_index=True)
            df.columns = df.columns.str.strip()

            if 'rat' in df.columns:
                df['rat'] = df['rat'].astype(str).str.strip()

            if 'mccmnc' in df.columns:
                df = df[df['mccmnc'].str.startswith(MCC_CI)]
            
            df = df.dropna(subset=['lat', 'lon', 'rsrp_dbm', 'rat'])
            logger.info(f"Total apres nettoyage : {len(df)} points\n")

        return df

    def _get_data_network(self):
        return self._get_data()[self._get_data()['rat'].isin(self.NETWORKS[self.network]['filter'])]

    def _get_legende(self):
        doc = Doc()
        with doc.tag('div', style="position:fixed;bottom:50px;right:50px;width:185px;background:rgba(255,255,255,0.95);border:2px solid #555;border-radius:8px;z-index:9999;font-size:12px;font-family:'Segoe UI',sans-serif;padding:10px 14px;box-shadow:3px 3px 8px rgba(0,0,0,0.25);"):
            with doc.tag('b', style="display:block;margin-bottom:8px;text-align:center;font-size:13px;"):
                doc.text("Qualite Signal (RSRP)")
            for rsrp, rsrp_range in self.RSRP_SCALE.items():
                with doc.tag('div', style="margin-bottom:4px;"):
                    with doc.tag('span', style=f"background:{self.RSRP_COLOR_SCALE[rsrp]};width:18px;height:10px;display:inline-block;border-radius:2px;margin-right:6px;"):
                        pass
                    doc.text(f"{rsrp} ({rsrp_range[0]} a {rsrp_range[1]} dBm)")
        return doc.getvalue()

    def _get_banner(self):
        doc = Doc()
        with doc.tag('div', style="position:fixed;bottom:10px;left:10px;background:rgba(0,0,0,0.75);color:white;padding:8px 20px;border-radius:20px;font-size:14px;font-family:'Segoe UI',sans-serif;"):
            with doc.tag('div', style="margin-bottom:4px;"):
                doc.text(f"Cote d'Ivoire &nbsp;|&nbsp; Couverture reseau mobile &nbsp;|&nbsp; <span style='color:#90EE90;'>{self.title}</span> &nbsp;|&nbsp; <b>{len(self.data)}</b> points mesures")
        return doc.getvalue()

    def generate_heatmap(self):
        default_lat, default_lon = 7.540, -5.547 # côte d'ivoire

        if not self.data.empty:
            center_lat = self.data['lat'].mean()
            center_lon = self.data['lon'].mean()
            zoom = 13
        else:
            print(f"Aucune donnee pour {self.title}, generation d'une carte vide.")
            center_lat, center_lon = default_lat, default_lon
            zoom = 12

        m = folium.Map(
            location=[center_lat, center_lon],
            zoom_start=zoom,
            tiles=None,
            prefer_canvas=True
        )

        # OpenStreetMap — noms rues, villes, pays — couche PAR DEFAUT
        folium.TileLayer(
            tiles='https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',
            attr='(c) OpenStreetMap contributors',
            name='OpenStreetMap (Villes & Rues)',
            overlay=False,
            control=True,
            show=True
        ).add_to(m)

        # Satellite ESRI courche secondaire representant mieux la vue satelite
        folium.TileLayer(
            tiles='https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
            attr='(c) ESRI World Imagery',
            name='Satellite (ESRI)',
            overlay=False,
            control=True,
            show=False
        ).add_to(m)

        # tracage du heatmap
        if not self.data.empty:
            df = self.data.copy()
            rsrp_min = df['rsrp_dbm'].min()
            rsrp_max = df['rsrp_dbm'].max()
            if rsrp_max != rsrp_min:
                df['intensity'] = (df['rsrp_dbm'] - rsrp_min) / (rsrp_max - rsrp_min)
            else:
                df['intensity'] = 1.0

            # ajout du heatmap
            HeatMap(
                df[['lat', 'lon', 'intensity']],
                radius=15,
                blur=10,
                min_opacity=0.5,
                gradient=self.RSRP_SCALE_PERCENT,
                max_zoom=17
            ).add_to(m)

            # ajout des point du vol drone
            cluster = MarkerCluster(name="Vol Drone", show=False)
            sample = df.sample(min(1000, len(df)), random_state=12)
            for _, row in sample.iterrows():
                rsrp = row['rsrp_dbm']
                folium.CircleMarker(
                    location=[row['lat'], row['lon']],
                    radius=5,
                    color=(
                        self.RSRP_COLOR_SCALE['Excellent'] if min(self.RSRP_SCALE['Excellent']) <= rsrp <= max(self.RSRP_SCALE['Excellent']) else
                        self.RSRP_COLOR_SCALE['Moyen'] if min(self.RSRP_SCALE['Moyen']) <= rsrp < max(self.RSRP_SCALE['Moyen'] )else
                        self.RSRP_COLOR_SCALE['Faible'] if min(self.RSRP_SCALE['Faible']) <= rsrp < max(self.RSRP_SCALE['Faible']) else
                        self.RSRP_COLOR_SCALE['Tres Faible']
                    ),
                    fill=True,
                    fill_opacity=0.8,
                    popup=folium.Popup(
                         "<b>Reseau :</b> " + self.network + "<br>"
                        "<b>RSRP :</b> " + f"{rsrp:.1f}" + " dBm<br>"
                        "<b>Lat :</b> " + f"{row['lat']:.5f}" + "<br>"
                        "<b>Lon :</b> " + f"{row['lon']:.5f}",
                        max_width=200
                    ),
                    tooltip=self.network + " | " + f"{rsrp:.0f}" + " dBm"
                ).add_to(cluster)
            cluster.add_to(m)
        # --- Plugins utilitaires ---
        MiniMap(toggle_display=True, tile_layer="OpenStreetMap").add_to(m)
        Fullscreen(position="topright", title="Plein ecran", title_cancel="Quitter").add_to(m)
        folium.LayerControl(position='topright', collapsed=False).add_to(m)

        m.get_root().html.add_child(folium.Element(self._get_legende()))
        m.get_root().html.add_child(folium.Element(self._get_banner()))
        m.save(self.output_name)
        logger.info("Fichier HTML cree : %s", self.output_name)

       

def main():
    HeatMapGenerator(network="3G", title="3G", output_name="output/heatmap_3G.html").generate_heatmap()
    HeatMapGenerator(network="4G", title="4G", output_name="output/heatmap_4G.html").generate_heatmap()
    HeatMapGenerator(network="5G", title="5G", output_name="output/heatmap_5G.html").generate_heatmap()


if __name__ == "__main__":
    main()
