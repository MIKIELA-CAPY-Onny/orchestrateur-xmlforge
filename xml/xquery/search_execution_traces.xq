(: =====================================================================
   search_execution_traces
   ---------------------------------------------------------------------
   Recherche les traces d execution des etapes orchestrees selon le
   statut et le service appele.

   Collection cible : executions, collection virtuelle materialisee par
   l application depuis les tables relationnelles request_executions,
   flow_steps, microservices et service_instances, puis exposee sous la
   forme d un document unique dont la structure est :

     executions
       execution id, requestId, step, service, instance, status,
                 attempt, durationMs, startedAt, finishedAt

   Parametres externes :
     $status  : statut cible, exemple "COMPLETED" ou "FAILED"
     $service : nom du microservice cible, exemple "svc-pay"

   Resultat :
     la sequence des elements execution correspondant aux criteres
     fournis. Un parametre omis elargit la recherche : fournir les deux
     valeurs produit un filtre croise, n en fournir aucun retourne
     l ensemble des traces.

   Conventions du moteur XQuery implemente dans app/db/xml_manager.py :
     - un parametre externe non fourni neutralise le predicat de la
       clause where qui l utilise
   ===================================================================== :)

declare variable $status external;
declare variable $service external;

for $trace in collection('executions')/execution
where $trace/@status = $status and $trace/@service = $service
return $trace