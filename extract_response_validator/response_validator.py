import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import logging
from config import logging_config

logger = logging.getLogger(__name__)


def validate_extracts(extracts, domain, required_fields, non_nullable_fields, nullable_fields=None):
    logger.info("Starting %s data validation", domain)
    
  
    if isinstance(extracts, list):
        logger.info("%s data is a list", domain)
    else:
        logger.error("%s data is not a list", domain)
        raise  TypeError(f"{domain} data is not a list")
    logger.info(
        "%s data successfully extracted. Records received: %d",
        domain,
        len(extracts)
    )
    if not extracts:
      logger.error("Extracted %s data is empty", domain)
      raise ValueError(f"Extracted {domain} data is empty")
    logger.info("%s data is not empty", domain)

    if nullable_fields is None:
       nullable_fields = []

    for field in required_fields:
      if field not in nullable_fields and field not in non_nullable_fields:
        raise ValueError  
      if field in nullable_fields and field in non_nullable_fields:
        raise ValueError 
    for nullable in nullable_fields:
      if nullable not in required_fields:
        raise ValueError

    for non_nullable in non_nullable_fields:
      if non_nullable not in required_fields:
        raise ValueError
         
      
      
    for extract in extracts:
        if isinstance(extract, dict):
          logger.info("%s record is a dictionary", domain)
        else:
          logger.error("%s data is not a dictionary", domain)
          raise TypeError(f"{domain} data is not a dictionary")
        
      
        for nullable in nullable_fields:
          if nullable not in extract:
            logger.error("%s is not present in the %s data", nullable, domain)
            raise ValueError(f"{nullable} is not present in the {domain} data")
      

        for non_nullable in non_nullable_fields:
           if non_nullable not in extract:
              logger.error("%s is not present in the %s data", non_nullable, domain)
              raise ValueError(f"{non_nullable} is not present in the {domain} data")
           
              
        
        for key, value in extract.items():
          if key in nullable_fields:
            if value == "":
              logger.error(f"{domain} %s has an empty value for field '%s'",
                            extract.get(f"{domain}_id"),
                            key)
              raise ValueError(
                    f"{domain} {extract.get(f'{domain}_id')} has an empty value for field '{key}'"
                )
            if value is None:
                pass
            

          if key in non_nullable_fields:
              
            if value == "":
              logger.error(f"{domain} %s has an empty value for field '%s'",
                              extract.get(f"{domain}_id"),
                              key)
              raise ValueError(
                      f"{domain} {extract.get(f'{domain}_id')} has an empty value for field '{key}'"
                )
            
            if value is None:
              logger.error(
                  "%s record %s contains NULL for non-nullable field '%s'",
                  domain,
                  extract.get(f"{domain}_id"),
                  key
              )
              raise ValueError(
                  f"{domain} {extract.get(f'{domain}_id')} contains NULL "
                  f"for non-nullable field '{key}'"
              )
                 
    logger.info(
        "%s data validation completed successfully. Records validated: %d",
        domain,
        len(extracts)
    )
    return extracts

