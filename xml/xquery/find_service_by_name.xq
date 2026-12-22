(: =====================================================================
   find_service_by_name
   ---------------------------------------------------------------------
   Recherche un microservice par nom exact dans la collection XML des
   services registres.

   Collection cible : xml/collections/services
   Convention de structure : chaque document de la collection porte une
   racine enveloppe services contenant un ou plusieurs elements service.

   Parametres externes :
     $name : nom exact du service recherche, exemple "svc-users"

   Resultat :
     la sequence des elements service dont l attribut name correspond,
     serialisee en XML. Resultat vide si aucun service ne correspond.

   Conventions du moteur XQuery implemente dans app/db/xml_manager.py :
     - collection nom itere la racine de chaque document present dans
       le dossier xml/collections/nom
     - doc chemin charge un document precis, chemin relatif au dossier
       des collections, exemple doc wsdl/ms_pay.wsdl
     - un parametre externe non fourni neutralise le predicat de la
       clause where qui l utilise
   ===================================================================== :)

declare variable $name external;

for $service in collection('services')/service
where $service/@name = $name
return $service