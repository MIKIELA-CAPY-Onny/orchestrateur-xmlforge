(: placeholder :)

declare variable $document external;
declare variable $operationName external;

for $operation in doc($document)/wsdl:definitions/wsdl:portType/wsdl:operation
where $operation/@name = $operationName
return $operation
